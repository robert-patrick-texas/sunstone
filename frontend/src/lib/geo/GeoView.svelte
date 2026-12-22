<!--
@component
Geographic view: sites and site-to-site links on a map. A site with no
position sits on a small ring amid the others: as large as the largest
site, a dashed ring with a question mark in it, in a color of its own, and
always labeled Needs location. Zooming in past
`DEVICE_ZOOM` opens each site into its devices and their links. Clicking a
site selects it and zooms in to its devices. A path, when shown, is drawn in
its own color with everything else faded. With live state, sites and
devices take their health colors and glyphs, and links their load colors;
links that are down or partly down are dashed, and links with no data dotted.
An impact is drawn like a path: affected sites, devices, and links in impact
styles, everything else faded. Resources are hexagons amid their members'
sites, with dotted leaders to them; with live state, in their status colors.
What is hidden from the map is left out, and devices are labeled by the
names they are shown by. Where the map is goes into `ui.camera`, for links;
a link's camera, if any, is where the map opens.
-->
<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import {
		LngLatBounds,
		Map as MapLibre,
		NavigationControl,
		setWorkerUrl,
		type AddLayerObject,
		type ExpressionSpecification,
		type FilterSpecification,
		type GeoJSONSource,
		type MapGeoJSONFeature,
		type PointLike,
		type SourceSpecification,
		type StyleSpecification
	} from 'maplibre-gl';
	import 'maplibre-gl/dist/maplibre-gl.css';
	// MapLibre looks for its worker next to its own module, which bundling moves;
	// hand it the worker's emitted URL instead.
	import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
	import type { Comparison } from '../api/discovery.ts';
	import type { Status, StatusReport } from '../api/status.ts';
	import { drawnLinks } from '../graph/drawn.ts';
	import type { Impact } from '../impact.ts';
	import { overrides } from '../overrides.svelte.ts';
	import { timed } from '../perf.ts';
	import type { LiveIndex } from '../live.ts';
	import type { PathResult } from '../paths.ts';
	import { fromLink, isPhysical, select, ui, type AnySelection } from '../state.svelte.ts';
	import { footprint } from '../layers.ts';
	import { STATUS_GLYPH, statusColor } from '../status.ts';
	import {
		COLOR,
		HEALTH_COLOR,
		IMPACT_COLOR,
		isDark,
		LINK_COLOR,
		ROLE_COLOR,
		utilBands
	} from '../theme.svelte.ts';
	import { deviceEnds, siteOf, type TopologyIndex } from '../topology.ts';
	import {
		DEVICE_ZOOM,
		devicePositions,
		deviceFeatures,
		linkFeatures,
		networkArcs,
		pairKey,
		resourceFeatures,
		resourcePositions,
		seenFeatures,
		siteFeatures,
		sitePairFeatures,
		sitePairs,
		sitePositions,
		type LonLat
	} from './geojson.ts';

	const {
		index,
		path,
		impact,
		live,
		status,
		discovery
	}: {
		index: TopologyIndex;
		path: PathResult | null;
		impact: Impact | null;
		live: LiveIndex | null;
		/** Every network's and resource's status, while live state is shown. */
		status: StatusReport | null;
		/** Discovery against the documentation, to draw when there is no path or impact. */
		discovery: Comparison | null;
	} = $props();

	setWorkerUrl(workerUrl);

	/** The map's own style, for a dark theme or a light one. */
	const styleUrl = (dark: boolean) =>
		`https://tiles.openfreemap.org/styles/${dark ? 'dark' : 'positron'}`;
	const SITE_FOCUS_ZOOM = 15;
	// Extra room at the bottom keeps sites clear of the legend.
	const FIT_PADDING = { top: 60, right: 60, bottom: 100, left: 60 };
	const DEVICE_FOCUS_ZOOM = 16.5;
	// Topmost first: the order clicks are resolved in when features overlap.
	const SOURCES = [
		'resources',
		'devices',
		'sites',
		'seen',
		'device-links',
		'site-links',
		'network-arcs'
	];
	const LINE_STYLES = ['', '-dashed', '-dotted'];
	const CLICKABLE = [
		'resources',
		'resource-labels',
		'devices',
		'sites',
		'seen-points',
		'seen-lines',
		'network-arcs',
		...['device-links', 'site-links'].flatMap((s) => LINE_STYLES.map((style) => s + style))
	];
	const FONT = ['Noto Sans Regular'];
	/** A resource's hexagon, center to corner, in pixels. */
	const HEX_RADIUS = 8;
	/** The ring a site that needs a location is drawn with, at size 1 (the largest a site gets), in pixels. */
	const NEEDS_LOCATION_RADIUS = 16;

	let container: HTMLDivElement;
	let map = $state.raw<MapLibre | null>(null);
	let lastFocus = ui.focusRequest;
	let lastFit = ui.fitRequest;
	let lastCamera = ui.cameraRequest;
	let lastPath = untrack(() => path);

	// The topology never changes while the view is open, so these are computed once.
	const places = untrack(() => sitePositions(index));
	/** The most devices a site has: a site that needs a location is drawn that large, to stand out. */
	const largest = untrack(() =>
		Math.max(1, ...[...index.devicesBySite.values()].map((d) => d.length))
	);
	const positions = untrack(() => devicePositions(index));
	const resourceAt = untrack(() => resourcePositions(index));
	// Which links each pair of sites has drawn changes with what is hidden.
	const pairs = $derived(sitePairs(index));
	const pairOfLink = $derived(
		new Map(pairs.flatMap((p) => p.linkIds.map((id) => [id, p.key] as const)))
	);

	const roleColor: ExpressionSpecification = $derived([
		'match',
		['get', 'role'],
		'wan-edge',
		ROLE_COLOR['wan-edge'],
		'core',
		ROLE_COLOR.core,
		'distribution',
		ROLE_COLOR.distribution,
		'access',
		ROLE_COLOR.access,
		COLOR.muted
	]);
	const isSelected: ExpressionSpecification = ['boolean', ['feature-state', 'selected'], false];
	const needsLocation: ExpressionSpecification = ['has', 'needsLocation'];
	/**
	 * A site's size, by the square root of its devices: `least` at 1 device,
	 * `most` at 225. One that needs a location is as large as the largest site.
	 */
	const siteSize = (least: number, most: number): ExpressionSpecification => [
		'interpolate',
		['linear'],
		['sqrt', ['case', needsLocation, largest, ['get', 'devices']]],
		1,
		least,
		15,
		most
	];
	const onPath: ExpressionSpecification = ['boolean', ['feature-state', 'path'], false];
	const onDrift: ExpressionSpecification = ['boolean', ['feature-state', 'drift'], false];
	/** Part of a named network shown. */
	const inNetwork: ExpressionSpecification = ['boolean', ['feature-state', 'inNetwork'], false];
	const FADED = 0.12;

	// Live styling applies only to features that carry live properties.
	const hasLive: ExpressionSpecification = ['has', 'health'];
	const healthIs = (h: string): ExpressionSpecification => ['==', ['get', 'health'], h];
	const healthFill: ExpressionSpecification = $derived([
		'match',
		['get', 'health'],
		'up',
		HEALTH_COLOR.up,
		'degraded',
		HEALTH_COLOR.degraded,
		'down',
		HEALTH_COLOR.down,
		'nodata',
		HEALTH_COLOR.nodata,
		'rgba(0, 0, 0, 0)'
	]);
	const loadColor = $derived([
		'match',
		['get', 'health'],
		'down',
		HEALTH_COLOR.down,
		'nodata',
		LINK_COLOR.nodata,
		'unmonitored',
		LINK_COLOR.unmonitored,
		['step', ['coalesce', ['get', 'util'], 0], utilBands()[0][1], ...utilBands().slice(1).flat()]
	] as ExpressionSpecification);
	// Impact styling applies only to features an impact touches.
	const hasImpact: ExpressionSpecification = ['has', 'impact'];
	const impactIs = (i: string): ExpressionSpecification => ['==', ['get', 'impact'], i];
	const impactFill: ExpressionSpecification = $derived([
		'match',
		['get', 'impact'],
		'failed',
		IMPACT_COLOR.failed,
		'exposed',
		IMPACT_COLOR.exposed,
		COLOR.background
	]);
	const impactLine: ExpressionSpecification = $derived([
		'match',
		['get', 'impact'],
		'lost',
		IMPACT_COLOR.failed,
		IMPACT_COLOR.exposed
	]);
	const valueIn = (key: string, values: string[]): ExpressionSpecification => [
		'in',
		['coalesce', ['get', key], ''],
		['literal', values]
	];
	// Links discovery does not see as documented, while discovery is shown.
	const drifted: ExpressionSpecification = ['has', 'drift'];
	const dashed: ExpressionSpecification = [
		'all',
		['!', drifted],
		['any', valueIn('health', ['down', 'partial']), valueIn('impact', ['lost', 'partial'])]
	];
	const dotted: ExpressionSpecification = [
		'all',
		['!', dashed],
		['any', drifted, valueIn('health', ['nodata'])]
	];
	// One layer per line style: dash patterns cannot vary feature by feature.
	const LINE_FILTER: Record<string, FilterSpecification> = {
		'': ['all', ['!', dashed], ['!', dotted]],
		'-dashed': dashed,
		'-dotted': dotted
	};
	const LINE_DASH: Record<string, number[] | undefined> = {
		'': undefined,
		'-dashed': [2, 1.5],
		'-dotted': [0.6, 1.6]
	};

	onMount(() => {
		// A link's camera wins over everything else, once.
		const camera = fromLink.camera;
		fromLink.camera = null;
		let dark = isDark();
		const m = new MapLibre({
			container,
			style: styleUrl(dark),
			...(camera
				? { center: [camera.lon, camera.lat] as LonLat, zoom: camera.zoom }
				: { bounds: allSitesBounds(), fitBoundsOptions: { padding: FIT_PADDING } }),
			attributionControl: { compact: true }
		});
		m.addControl(new NavigationControl({ showCompass: false }), 'top-right');
		const draw = () => {
			drawLayers(
				m,
				untrack(() => live)
			);
			map = m;
		};
		m.on('load', () => {
			draw();
			m.on('style.load', draw);
			m.on('click', (e) => onClick(featureAt(m, e.point)));
			m.on('mousemove', (e) => {
				m.getCanvas().style.cursor = featureAt(m, e.point) ? 'pointer' : '';
			});
			m.on('moveend', () => {
				const c = m.getCenter();
				ui.camera = { lon: c.lng, lat: c.lat, zoom: m.getZoom() };
			});
			// On opening, a shown path matters more than the selection (often its end).
			if (camera) return;
			if (path) fitDevices(m, [...path.devices.keys()]);
			else if (ui.selection) focus(m, ui.selection);
		});

		// A new theme draws the layers here in its colors. From a dark one to a
		// light one, or back, the map's own style is loaded first; when that fails,
		// the map stays as it is.
		const closed = new AbortController();
		const { signal } = closed;
		const restyle = async () => {
			const wanted = isDark();
			if (wanted === dark) {
				if (map) draw();
				return;
			}
			let style: StyleSpecification;
			try {
				const response = await fetch(styleUrl(wanted), { signal });
				if (!response.ok) return;
				style = await response.json();
			} catch {
				return;
			}
			// The theme may have changed again while it loaded.
			if (isDark() !== wanted || dark === wanted) return;
			dark = wanted;
			map = null;
			m.setStyle(style, { diff: false });
		};
		window.addEventListener('themechange', restyle, { signal });
		return () => {
			closed.abort();
			m.remove();
		};
	});

	/**
	 * Draw everything over the map's own style. What is there already only
	 * takes the colors of the theme on the page: what is faded, selected, or
	 * shown stays so.
	 */
	function drawLayers(m: MapLibre, l: LiveIndex | null): void {
		const i = untrack(() => impact);
		const addSource = (id: string, source: SourceSpecification) => {
			if (!m.getSource(id)) m.addSource(id, source);
		};
		const addImage = (id: string, image: ImageData) => {
			if (m.hasImage(id)) m.updateImage(id, image);
			else m.addImage(id, image, { pixelRatio: 2 });
		};
		const addLayer = (layer: AddLayerObject) => {
			if (!m.getLayer(layer.id)) {
				m.addLayer(layer);
				return;
			}
			for (const [name, value] of Object.entries('paint' in layer ? (layer.paint ?? {}) : {})) {
				if (name.endsWith('-color')) m.setPaintProperty(layer.id, name as 'line-color', value);
			}
		};
		addSource('site-links', {
			type: 'geojson',
			data: sitePairFeatures(index, pairs, l, i),
			promoteId: 'key'
		});
		addSource('sites', { type: 'geojson', data: siteFeatures(index, l, i), promoteId: 'code' });
		addSource('device-links', {
			type: 'geojson',
			data: linkFeatures(drawnLinks(index), positions, l, i),
			promoteId: 'id'
		});
		addSource('devices', {
			type: 'geojson',
			data: deviceFeatures(index, positions, l, i),
			promoteId: 'name'
		});
		for (const style of LINE_STYLES) {
			const dash = LINE_DASH[style];
			addLayer({
				id: `site-links${style}`,
				type: 'line',
				source: 'site-links',
				maxzoom: DEVICE_ZOOM,
				filter: LINE_FILTER[style],
				layout: { 'line-cap': 'round' },
				paint: {
					'line-color': [
						'case',
						isSelected,
						COLOR.selected,
						onPath,
						COLOR.path,
						drifted,
						COLOR.drift,
						hasImpact,
						impactLine,
						hasLive,
						loadColor,
						COLOR.wan
					],
					'line-opacity': ['case', isSelected, 1, 0.55],
					'line-width': [
						'interpolate',
						['linear'],
						['get', 'capacity'],
						1_000,
						1.2,
						20_000,
						3,
						200_000,
						6
					],
					...(dash ? { 'line-dasharray': dash } : {})
				}
			});
		}
		// Resources: dotted leaders from each to its members' sites, under the sites.
		addSource('resources', {
			type: 'geojson',
			data: resourceFeatures(
				index,
				resourceAt,
				untrack(() => status)
			),
			promoteId: 'id'
		});
		addLayer({
			id: 'resource-leaders',
			type: 'line',
			source: 'resources',
			maxzoom: DEVICE_ZOOM,
			filter: ['==', ['geometry-type'], 'LineString'],
			layout: { 'line-cap': 'round' },
			paint: {
				'line-color': ['case', isSelected, COLOR.selected, COLOR.muted],
				'line-width': ['case', isSelected, 2, 1.2],
				'line-opacity': ['case', isSelected, 1, 0.5],
				'line-dasharray': [0.2, 3]
			}
		});
		// Tunnels of the networks shown, as arcs between their sites.
		addSource('network-arcs', {
			type: 'geojson',
			data: networkArcs(
				index,
				untrack(() => ui.networks),
				l
			),
			promoteId: 'id'
		});
		addLayer({
			id: 'network-arcs',
			type: 'line',
			source: 'network-arcs',
			layout: { 'line-cap': 'round' },
			paint: {
				'line-color': ['case', isSelected, COLOR.selected, ['get', 'color']],
				'line-width': ['case', isSelected, 3, ['get', 'dynamic'], 1, 1.8],
				'line-opacity': 0.9,
				'line-dasharray': [3, 2]
			}
		});
		for (const style of LINE_STYLES) {
			const dash = LINE_DASH[style];
			addLayer({
				id: `device-links${style}`,
				type: 'line',
				source: 'device-links',
				minzoom: DEVICE_ZOOM,
				filter: LINE_FILTER[style],
				paint: {
					'line-color': [
						'case',
						isSelected,
						COLOR.selected,
						onPath,
						COLOR.path,
						drifted,
						COLOR.drift,
						hasImpact,
						impactLine,
						hasLive,
						loadColor,
						['==', ['get', 'kind'], 'wan'],
						COLOR.wan,
						COLOR.lan
					],
					'line-width': ['interpolate', ['linear'], ['get', 'speed'], 1_000, 1, 100_000, 3],
					...(dash ? { 'line-dasharray': dash } : {})
				}
			});
		}
		const ring: ExpressionSpecification = [
			'case',
			isSelected,
			COLOR.selected,
			onPath,
			COLOR.path,
			onDrift,
			COLOR.drift,
			impactIs('cutoff'),
			IMPACT_COLOR.cutoff,
			hasImpact,
			COLOR.background,
			healthIs('unmonitored'),
			HEALTH_COLOR.unmonitored,
			healthIs('nodata'),
			COLOR.text,
			COLOR.background
		];
		addLayer({
			id: 'sites',
			type: 'circle',
			source: 'sites',
			maxzoom: DEVICE_ZOOM,
			paint: {
				'circle-radius': siteSize(5, 16),
				// One that needs a location is clear: its own mark is drawn over it.
				'circle-color': [
					'case',
					needsLocation,
					'rgba(0, 0, 0, 0)',
					hasImpact,
					impactFill,
					hasLive,
					healthFill,
					COLOR.site
				],
				'circle-opacity': 0.9,
				'circle-stroke-color': ring,
				'circle-stroke-width': [
					'case',
					isSelected,
					3,
					onPath,
					3,
					onDrift,
					3,
					impactIs('cutoff'),
					2.5,
					needsLocation,
					0,
					1.5
				]
			}
		});
		addLayer({
			id: 'devices',
			type: 'circle',
			source: 'devices',
			minzoom: DEVICE_ZOOM,
			paint: {
				'circle-radius': ['interpolate', ['linear'], ['zoom'], DEVICE_ZOOM, 3, 18, 9],
				'circle-color': ['case', hasImpact, impactFill, hasLive, healthFill, roleColor],
				'circle-stroke-color': ring,
				'circle-stroke-width': [
					'case',
					isSelected,
					3,
					onPath,
					3,
					onDrift,
					2.5,
					impactIs('cutoff'),
					2,
					hasImpact,
					1,
					['any', healthIs('unmonitored'), healthIs('nodata')],
					1.5,
					1
				]
			}
		});
		addLayer({
			id: 'device-glyphs',
			type: 'symbol',
			source: 'devices',
			minzoom: DEVICE_ZOOM,
			filter: ['has', 'glyph'],
			layout: {
				'text-field': ['get', 'glyph'],
				'text-font': FONT,
				'text-size': ['interpolate', ['linear'], ['zoom'], DEVICE_ZOOM, 6, 18, 12],
				'text-allow-overlap': true,
				'text-ignore-placement': true
			},
			paint: { 'text-color': COLOR.background }
		});
		// What discovery sees that the documentation does not have, over the rest.
		addSource('seen', {
			type: 'geojson',
			data: seenFeatures(
				index,
				untrack(() => discovery?.seen ?? []),
				positions
			)
		});
		addLayer({
			id: 'seen-lines',
			type: 'line',
			source: 'seen',
			minzoom: DEVICE_ZOOM,
			filter: ['==', ['geometry-type'], 'LineString'],
			paint: { 'line-color': COLOR.drift, 'line-width': 2, 'line-dasharray': [2, 1.5] }
		});
		addLayer({
			id: 'seen-points',
			type: 'circle',
			source: 'seen',
			minzoom: DEVICE_ZOOM,
			filter: ['==', ['geometry-type'], 'Point'],
			paint: {
				'circle-radius': ['interpolate', ['linear'], ['zoom'], DEVICE_ZOOM, 3, 18, 9],
				'circle-color': COLOR.background,
				'circle-stroke-color': COLOR.drift,
				'circle-stroke-width': 2
			}
		});
		addLayer({
			id: 'seen-labels',
			type: 'symbol',
			source: 'seen',
			minzoom: 15.5,
			filter: ['==', ['geometry-type'], 'Point'],
			layout: {
				'text-field': ['get', 'label'],
				'text-font': FONT,
				'text-size': 10,
				'text-offset': [0, 0.9],
				'text-anchor': 'top'
			},
			paint: {
				'text-color': COLOR.text,
				'text-halo-color': COLOR.background,
				'text-halo-width': 1.5
			}
		});
		addLayer({
			id: 'site-labels',
			type: 'symbol',
			source: 'sites',
			layout: {
				'text-field': ['coalesce', ['get', 'label'], ['get', 'code']],
				'text-font': FONT,
				'text-size': 12,
				'text-offset': [0, 1.3],
				'text-anchor': 'top'
			},
			paint: {
				'text-color': COLOR.text,
				'text-halo-color': COLOR.background,
				'text-halo-width': 1.5
			}
		});
		// The transports each site has circuits into, under its name.
		addLayer({
			id: 'site-transports',
			type: 'symbol',
			source: 'sites',
			maxzoom: DEVICE_ZOOM,
			filter: ['has', 'transports'],
			layout: {
				'text-field': ['get', 'transports'],
				'text-font': FONT,
				'text-size': 10,
				'text-offset': [0, 2.6],
				'text-anchor': 'top'
			},
			paint: {
				'text-color': COLOR.muted,
				'text-halo-color': COLOR.background,
				'text-halo-width': 1.5
			}
		});
		// A site that needs a location, over the other sites' labels: its mark
		// and its label are always shown, and labels they meet give way.
		addImage(
			'needs-location',
			unplacedMark(COLOR.needsLocation, COLOR.background, NEEDS_LOCATION_RADIUS)
		);
		addLayer({
			id: 'site-needs-location',
			type: 'symbol',
			source: 'sites',
			maxzoom: DEVICE_ZOOM,
			filter: needsLocation,
			layout: {
				'icon-image': 'needs-location',
				'icon-size': siteSize(5 / NEEDS_LOCATION_RADIUS, 16 / NEEDS_LOCATION_RADIUS),
				'icon-allow-overlap': true
			}
		});
		addLayer({
			id: 'site-needs-location-labels',
			type: 'symbol',
			source: 'sites',
			filter: needsLocation,
			layout: {
				'text-field': 'Needs location',
				'text-font': FONT,
				'text-size': 11,
				'text-offset': [0, -1.8],
				'text-anchor': 'bottom',
				'text-allow-overlap': true
			},
			paint: {
				'text-color': COLOR.needsLocation,
				'text-halo-color': COLOR.background,
				'text-halo-width': 1.5
			}
		});
		// Resources' hexagons over everything at their zoom: a ring under one selected,
		// the status color and glyph with live state, and the name beside it.
		addImage('resource-none', hexagon(COLOR.muted, COLOR.background, HEX_RADIUS));
		for (const s of Object.keys(STATUS_GLYPH) as Status[]) {
			addImage(`resource-${s}`, hexagon(statusColor(s), COLOR.background, HEX_RADIUS));
		}
		addImage('resource-ring', hexagon(COLOR.selected, COLOR.selected, HEX_RADIUS + 3));
		const resourcePoint: FilterSpecification = ['==', ['geometry-type'], 'Point'];
		addLayer({
			id: 'resource-rings',
			type: 'symbol',
			source: 'resources',
			maxzoom: DEVICE_ZOOM,
			filter: resourcePoint,
			layout: {
				'icon-image': 'resource-ring',
				'icon-allow-overlap': true,
				'icon-ignore-placement': true
			},
			paint: { 'icon-opacity': ['case', isSelected, 1, 0] }
		});
		addLayer({
			id: 'resources',
			type: 'symbol',
			source: 'resources',
			maxzoom: DEVICE_ZOOM,
			filter: resourcePoint,
			layout: {
				'icon-image': ['concat', 'resource-', ['coalesce', ['get', 'status'], 'none']],
				'icon-allow-overlap': true,
				'icon-ignore-placement': true,
				'text-field': ['coalesce', ['get', 'glyph'], ''],
				'text-font': FONT,
				'text-size': 11,
				'text-allow-overlap': true,
				'text-ignore-placement': true
			},
			paint: { 'text-color': COLOR.background }
		});
		addLayer({
			id: 'resource-labels',
			type: 'symbol',
			source: 'resources',
			maxzoom: DEVICE_ZOOM,
			filter: resourcePoint,
			layout: {
				'text-field': ['get', 'name'],
				'text-font': FONT,
				'text-size': 11,
				'text-offset': [1.1, 0],
				'text-anchor': 'left'
			},
			paint: {
				'text-color': COLOR.text,
				'text-halo-color': COLOR.background,
				'text-halo-width': 1.5
			}
		});
		addLayer({
			id: 'device-labels',
			type: 'symbol',
			source: 'devices',
			minzoom: 15.5,
			layout: {
				'text-field': ['get', 'label'],
				'text-font': FONT,
				'text-size': 10,
				'text-offset': [0, 0.9],
				'text-anchor': 'top'
			},
			paint: {
				'text-color': COLOR.text,
				'text-halo-color': COLOR.background,
				'text-halo-width': 1.5
			}
		});
	}

	function featureAt(m: MapLibre, point: { x: number; y: number }): MapGeoJSONFeature | undefined {
		const box: [PointLike, PointLike] = [
			[point.x - 4, point.y - 4],
			[point.x + 4, point.y + 4]
		];
		const found = m.queryRenderedFeatures(box, { layers: CLICKABLE });
		for (const source of SOURCES) {
			const feature = found.find((f) => f.source === source);
			if (feature) return feature;
		}
		return undefined;
	}

	function onClick(feature: MapGeoJSONFeature | undefined): void {
		const p = feature?.properties ?? {};
		switch (feature?.source) {
			case 'resources':
				return select({ kind: 'resource', id: String(p['name']) });
			case 'devices':
				return select({ kind: 'device', id: String(p['name']) });
			case 'sites':
				return select({ kind: 'site', id: String(p['code']) }, true);
			case 'device-links':
				return select({ kind: 'links', ids: [String(p['id'])] });
			case 'seen':
				// Seen but not documented: the device it hangs off.
				return select({ kind: 'device', id: String(p['device']) });
			case 'network-arcs':
				return select(
					p['tunnel']
						? { kind: 'tunnel', id: String(p['tunnel']) }
						: { kind: 'fabric', id: String(p['fabric']) }
				);
			case 'site-links': {
				const pair = pairs.find((x) => x.key === p['key']);
				return select(pair ? { kind: 'links', ids: pair.linkIds } : null);
			}
			default:
				return select(null);
		}
	}

	// Cables discovery sees but the documentation does not have, while it is shown.
	$effect(() => {
		const [m, seen] = [map, discovery?.seen ?? []];
		if (!m) return;
		const source = m.getSource('seen') as GeoJSONSource | undefined;
		source?.setData(seenFeatures(index, seen, positions));
	});

	// Links discovery disagrees about, while discovery is shown.
	const drift = $derived.by(() => {
		if (!discovery || path || impact) return null;
		const checks = Object.entries(discovery.links);
		return new Set(
			checks.filter(([, c]) => c === 'mismatch' || c === 'not-seen').map(([id]) => id)
		);
	});

	// Named networks chosen, live state turned on or off, an impact shown, or
	// something hidden or shown again, redraw their tunnels.
	$effect(() => {
		const [m, networks, l, i] = [map, ui.networks, live, impact];
		if (!m) return;
		const source = m.getSource('network-arcs') as GeoJSONSource | undefined;
		source?.setData(networkArcs(index, networks, l, i));
		// While an impact is shown, the tunnels it leaves up fade with the rest.
		m.setPaintProperty(
			'network-arcs',
			'line-opacity',
			i ? ['case', isSelected, 1, hasImpact, 1, FADED] : 0.9
		);
	});

	// New snapshots and status, a new impact or discovery, or something hidden,
	// shown again, or renamed, replace the features.
	$effect(() => {
		const [m, l, i, d, s, p] = [map, live, impact, drift, status, pairs];
		void [overrides.list, overrides.rules, overrides.showHidden];
		if (!m) return;
		untrack(() =>
			timed('map update', () => {
				const update = (id: string, data: GeoJSON.FeatureCollection) =>
					(m.getSource(id) as GeoJSONSource | undefined)?.setData(data);
				update('sites', siteFeatures(index, l, i));
				update('site-links', sitePairFeatures(index, p, l, i, d));
				update('devices', deviceFeatures(index, positions, l, i));
				update('device-links', linkFeatures(drawnLinks(index), positions, l, i, d));
				update('resources', resourceFeatures(index, resourceAt, s));
			})
		);
	});

	$effect(() => {
		const m = map;
		const selection = ui.selection;
		if (!m) return;
		for (const source of SOURCES) m.removeFeatureState({ source });
		if (path) {
			const trace = (source: string, id: string) =>
				m.setFeatureState({ source, id }, { path: true });
			for (const device of path.devices.keys()) {
				trace('devices', device);
				trace('sites', siteOf(index, device));
			}
			for (const id of path.links) {
				trace('device-links', id);
				const pair = pairOfLink.get(id);
				if (pair) trace('site-links', pair);
			}
		}
		// Discovery, when shown, marks what disagrees with the documentation.
		// Links carry it as a property instead, so they can be dotted.
		if (!path && !impact && discovery) {
			for (const device of new Set(discovery.findings.flatMap((f) => f.devices))) {
				m.setFeatureState({ source: 'devices', id: device }, { drift: true });
				m.setFeatureState({ source: 'sites', id: siteOf(index, device) }, { drift: true });
			}
		}
		// Named networks shown, when nothing else is: what is in them stands out.
		const networks = ui.networks;
		const inNetworks = !path && !impact && !discovery && networks.length > 0;
		if (inNetworks) {
			const part = (source: string, id: string) =>
				m.setFeatureState({ source, id }, { inNetwork: true });
			for (const name of networks) {
				const where = footprint(index, { kind: 'network', id: name });
				for (const site of where.sites) part('sites', site);
				for (const device of where.devices) part('devices', device);
				for (const id of where.links) {
					part('device-links', id);
					const pair = pairOfLink.get(id);
					if (pair) part('site-links', pair);
				}
			}
		}
		const involved: ExpressionSpecification = ['any', onDrift, drifted];
		const shown =
			path !== null
				? onPath
				: impact !== null
					? hasImpact
					: discovery
						? involved
						: inNetworks
							? inNetwork
							: null;
		fade(m, shown, live !== null, shown !== null && !inNetworks);
		const mark = (source: string, id: string) =>
			m.setFeatureState({ source, id }, { selected: true });
		if (selection?.kind === 'device') {
			mark('devices', selection.id);
			mark('sites', siteOf(index, selection.id));
		} else if (selection?.kind === 'site') {
			mark('sites', selection.id);
		} else if (selection?.kind === 'links') {
			for (const id of selection.ids) {
				mark('device-links', id);
				const pair = pairOfLink.get(id);
				if (pair) mark('site-links', pair);
			}
		} else if (selection) {
			// A network, transport, tunnel, and so on: everywhere it is.
			const where = footprint(index, selection);
			if (selection.kind === 'resource') {
				// A resource's own hexagon too, and its leaders to those sites.
				mark('resources', selection.id);
				for (const site of where.sites) mark('resources', `${selection.id}|${site}`);
			}
			for (const site of where.sites) mark('sites', site);
			for (const device of where.devices) mark('devices', device);
			for (const id of where.links) {
				mark('device-links', id);
				const pair = pairOfLink.get(id);
				if (pair) mark('site-links', pair);
			}
		}
	});

	$effect(() => {
		const request = ui.focusRequest;
		const m = map;
		if (!m || request === lastFocus) return;
		lastFocus = request;
		untrack(() => ui.selection && focus(m, ui.selection));
	});

	$effect(() => {
		const request = ui.fitRequest;
		const m = map;
		if (!m || request === lastFit) return;
		lastFit = request;
		m.fitBounds(allSitesBounds(), { padding: FIT_PADDING });
	});

	// Back and Forward return the map to where it was.
	$effect(() => {
		const request = ui.cameraRequest;
		const m = map;
		if (!m || request === lastCamera) return;
		lastCamera = request;
		const camera = fromLink.camera;
		fromLink.camera = null;
		if (camera) m.flyTo({ center: [camera.lon, camera.lat], zoom: camera.zoom });
	});

	// A newly shown path is brought into view.
	$effect(() => {
		const [m, p] = [map, path];
		if (!m || p === lastPath) return;
		lastPath = p;
		if (p) untrack(() => fitDevices(m, [...p.devices.keys()]));
	});

	/**
	 * While a path or an impact is shown, everything else fades. Live load
	 * colors need more opacity. Resources, set aside, fade for a path, an
	 * impact, or discovery; being in no network, not for networks shown.
	 */
	function fade(
		m: MapLibre,
		shown: ExpressionSpecification | null,
		liveShown: boolean,
		aside: boolean
	): void {
		const opacity = (normal: number): ExpressionSpecification =>
			shown ? ['case', isSelected, 1, shown, 1, FADED] : ['case', isSelected, 1, normal];
		for (const style of LINE_STYLES) {
			m.setPaintProperty(`site-links${style}`, 'line-opacity', opacity(liveShown ? 0.9 : 0.55));
			m.setPaintProperty(`device-links${style}`, 'line-opacity', opacity(1));
		}
		m.setPaintProperty('sites', 'circle-opacity', opacity(0.9));
		m.setPaintProperty('devices', 'circle-opacity', opacity(1));
		// Outlines and glyphs fade with their circles.
		m.setPaintProperty('sites', 'circle-stroke-opacity', opacity(1));
		m.setPaintProperty('site-needs-location', 'icon-opacity', opacity(1));
		m.setPaintProperty('devices', 'circle-stroke-opacity', opacity(1));
		m.setPaintProperty('device-glyphs', 'text-opacity', opacity(1));
		const back = (normal: number): ExpressionSpecification => [
			'case',
			isSelected,
			1,
			aside ? FADED : normal
		];
		m.setPaintProperty('resource-leaders', 'line-opacity', back(0.5));
		m.setPaintProperty('resources', 'icon-opacity', back(1));
		m.setPaintProperty('resources', 'text-opacity', back(1));
		m.setPaintProperty('resource-labels', 'text-opacity', back(1));
	}

	/**
	 * A resource's hexagon, pointed at the sides as in the logical view, drawn
	 * at twice its size for sharp screens.
	 *
	 * @param fill - Its color.
	 * @param stroke - Its outline's color.
	 * @param radius - Center to corner, in pixels.
	 * @returns The image, for `addImage` with a pixel ratio of 2.
	 */
	function hexagon(fill: string, stroke: string, radius: number): ImageData {
		const side = 4 * (radius + 2);
		const canvas = document.createElement('canvas');
		canvas.width = canvas.height = side;
		const ctx = canvas.getContext('2d') as CanvasRenderingContext2D;
		ctx.beginPath();
		for (let i = 0; i < 6; i++) {
			const angle = (i * Math.PI) / 3;
			ctx.lineTo(side / 2 + 2 * radius * Math.cos(angle), side / 2 + 2 * radius * Math.sin(angle));
		}
		ctx.closePath();
		ctx.fillStyle = fill;
		ctx.fill();
		ctx.lineWidth = 3;
		ctx.strokeStyle = stroke;
		ctx.stroke();
		return ctx.getImageData(0, 0, side, side);
	}

	/**
	 * The mark of a site that needs a location: a dashed ring with a question
	 * mark in it, over the map's own color so lines under it do not show
	 * through, drawn at twice its size for sharp screens.
	 *
	 * @param color - Its color.
	 * @param fill - What is inside the ring: the map's background.
	 * @param radius - Center to the middle of its line, in pixels.
	 * @returns The image, for `addImage` with a pixel ratio of 2.
	 */
	function unplacedMark(color: string, fill: string, radius: number): ImageData {
		const side = 4 * (radius + 2);
		const canvas = document.createElement('canvas');
		canvas.width = canvas.height = side;
		const ctx = canvas.getContext('2d') as CanvasRenderingContext2D;
		ctx.beginPath();
		ctx.arc(side / 2, side / 2, 2 * radius, 0, 2 * Math.PI);
		ctx.fillStyle = fill;
		ctx.fill();
		ctx.setLineDash([10, 6]);
		ctx.lineWidth = 8;
		ctx.strokeStyle = color;
		ctx.stroke();
		ctx.font = `bold ${2.6 * radius}px sans-serif`;
		ctx.textAlign = 'center';
		ctx.textBaseline = 'middle';
		ctx.fillStyle = color;
		ctx.fillText('?', side / 2, side / 2 + 0.1 * radius);
		return ctx.getImageData(0, 0, side, side);
	}

	/** Fit devices in view: their ring positions within one site, else their sites. */
	function fitDevices(m: MapLibre, devices: string[]): void {
		const sameSite = new Set(devices.map((d) => siteOf(index, d))).size === 1;
		const points: LonLat[] = devices.flatMap((d) => {
			const at = sameSite ? positions.get(d) : places.get(siteOf(index, d));
			return at ? [at] : [];
		});
		if (points.length) m.fitBounds(bounds(points), { padding: 120, maxZoom: 17 });
	}

	function focus(m: MapLibre, selection: AnySelection): void {
		if (!isPhysical(selection)) {
			const sites = [...footprint(index, selection).sites]
				.map((code) => places.get(code))
				.filter((p) => p !== undefined);
			const [one] = sites;
			if (sites.length === 1 && one) {
				m.flyTo({ center: one, zoom: Math.max(m.getZoom(), SITE_FOCUS_ZOOM) });
			} else if (one) {
				m.fitBounds(bounds(sites), { padding: FIT_PADDING });
			}
			return;
		}
		if (selection.kind === 'device') {
			const at = positions.get(selection.id);
			if (at) m.flyTo({ center: at, zoom: Math.max(m.getZoom(), DEVICE_FOCUS_ZOOM) });
		} else if (selection.kind === 'site') {
			const at = places.get(selection.id);
			if (at) m.flyTo({ center: at, zoom: Math.max(m.getZoom(), SITE_FOCUS_ZOOM) });
		} else {
			const ends = selection.ids.flatMap((id) => {
				const link = index.links.get(id);
				return link ? deviceEnds(link).map((e) => e.device) : [];
			});
			fitDevices(m, ends);
		}
	}

	function bounds(points: LonLat[]): LngLatBounds {
		return points.reduce((b, p) => b.extend(p), new LngLatBounds(points[0], points[0]));
	}

	function allSitesBounds(): LngLatBounds {
		return bounds([...places.values()]);
	}
</script>

<div class="map" bind:this={container}></div>
<div class="tools">
	<button onclick={() => map?.fitBounds(allSitesBounds(), { padding: FIT_PADDING })}>
		Fit all sites
	</button>
</div>

<style>
	.map {
		position: absolute;
		inset: 0;
	}
	.tools {
		position: absolute;
		top: 12px;
		left: 12px;
		display: flex;
		gap: 6px;
	}
</style>
