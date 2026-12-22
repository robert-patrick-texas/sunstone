import { afterEach, describe, expect, it } from 'vitest';
import { fixture, fixtureIndex, layeredFixture, layeredIndex } from '../test-fixture.ts';
import { DEPTH_COLOR, IMPACT_COLOR, TUNNEL_COLOR } from '../theme.svelte.ts';
import type { NetworkState } from '../api/state.ts';
import type { StatusReport } from '../api/status.ts';
import type { Resource, Site, Topology } from '../api/topology.ts';
import type { Impact } from '../impact.ts';
import { indexState } from '../live.ts';
import { overrides, target } from '../overrides.svelte.ts';
import {
	deviceFeatures,
	devicePositions,
	linkFeatures,
	needingLocation,
	networkArcs,
	pairKey,
	resourceFeatures,
	resourcePositions,
	siteFeatures,
	sitePairFeatures,
	sitePairs,
	sitePositions,
	type LonLat
} from './geojson.ts';
import { indexTopology } from '../topology.ts';

describe('sitePairs', () => {
	it('groups inter-site links by unordered site pair and skips intra-site links', () => {
		const pairs = sitePairs(fixtureIndex());
		const summary = Object.fromEntries(pairs.map((p) => [p.key, p.capacityMbps]));
		expect(summary).toEqual({ 'A|B': 100_000, 'A|C': 1_000, 'B|C': 1_000 });
	});

	it('keys pairs the same way whichever site comes first', () => {
		expect(pairKey('C', 'A')).toBe(pairKey('A', 'C'));
	});
});

/**
 * The tiny topology with sites that have no position: those named lose
 * their coordinates, and sites with no devices and no position are added.
 */
function unplaced(codes: string[], added: string[] = []) {
	const t: Topology = structuredClone(fixture);
	const none = (code: string): Site => ({ code, name: code, position: null });
	t.sites = [
		...t.sites.map((s) => (codes.includes(s.code) ? { ...none(s.code), region: s.region } : s)),
		...added.map(none)
	];
	return indexTopology(t);
}

/** How far apart two points are, in degrees of latitude, east and west scaled at their latitude. */
function apart([x1, y1]: LonLat, [x2, y2]: LonLat): number {
	return Math.hypot((x2 - x1) * Math.cos((((y1 + y2) / 2) * Math.PI) / 180), y2 - y1);
}

describe('sitePositions', () => {
	afterEach(() => {
		overrides.list = [];
	});

	it('puts each site at its position', () => {
		expect(sitePositions(fixtureIndex()).get('C')).toEqual([-95.4, 29.8]);
	});

	it('rings the sites with no position around the middle of the others, a step apart', () => {
		const at = sitePositions(unplaced([], ['D', 'E', 'F', 'G']));
		const middle: LonLat = [(-96.8 - 77.5 - 95.4) / 3, (32.8 + 39.0 + 29.8) / 3];
		// A step is 6% of the span of the sites placed: 19.3 degrees, from A to B.
		const step = 0.06 * (96.8 - 77.5);
		const ring = ['D', 'E', 'F', 'G'].map((code): LonLat => at.get(code) ?? [NaN, NaN]);
		for (const p of ring) expect(apart(p, middle)).toBeCloseTo(step, 2);
		// The first goes north, the next east.
		expect(ring[0]?.[0]).toBeCloseTo(middle[0], 6);
		expect(ring[0]?.[1]).toBeCloseTo(middle[1] + step, 6);
		expect(ring[1]?.[0]).toBeGreaterThan(middle[0]);
		for (const [i, p] of ring.entries()) {
			expect(apart(p, ring[(i + 1) % ring.length] ?? p)).toBeGreaterThanOrEqual(step);
		}
	});

	it('widens the ring so many sites stay a step apart', () => {
		const added = Array.from({ length: 12 }, (_, i) => `N${i}`);
		const at = sitePositions(unplaced([], added));
		const ring = added.map((code): LonLat => at.get(code) ?? [NaN, NaN]);
		const step = 0.06 * (96.8 - 77.5);
		for (const [i, p] of ring.entries()) {
			expect(apart(p, ring[(i + 1) % ring.length] ?? p)).toBeCloseTo(step, 1);
		}
	});

	it('rings them around the middle of the contiguous US when no site has a position', () => {
		const at = [...sitePositions(unplaced(['A', 'B', 'C'])).values()];
		expect(at).toHaveLength(3);
		const lon = at.reduce((sum, [x]) => sum + x, 0) / at.length;
		const lat = at.reduce((sum, [, y]) => sum + y, 0) / at.length;
		expect(lon).toBeCloseTo(-98.58, 6);
		expect(lat).toBeCloseTo(39.83, 6);
	});

	it('draws a site with no position, its devices, and its links there, marked', () => {
		const index = unplaced(['C']);
		const at = sitePositions(index).get('C') ?? [NaN, NaN];
		const sites = siteFeatures(index).features;
		const c = sites.find((f) => f.properties?.['code'] === 'C');
		expect(c?.geometry.coordinates).toEqual(at);
		expect(c?.properties).toMatchObject({ needsLocation: true });
		expect(sites.find((f) => f.properties?.['code'] === 'A')?.properties).not.toHaveProperty(
			'needsLocation'
		);
		expect(apart(devicePositions(index).get('c-acc-01') ?? [0, 0], at)).toBeLessThan(0.01);
		const pair = sitePairFeatures(index, sitePairs(index)).features.find(
			(f) => f.properties?.['key'] === 'A|C'
		);
		expect(pair?.geometry.coordinates).toContainEqual(at);
	});

	it('counts the sites that need a location, but those hidden from the map', () => {
		const index = unplaced(['B', 'C']);
		expect(needingLocation(index)).toBe(2);
		overrides.list = [
			{
				id: 'o1',
				target: target('site', 'B'),
				kind: 'hide-map',
				note: '',
				by: 'Pat',
				at: '2026-12-16T12:00:00Z',
				state: 'active'
			}
		];
		expect(needingLocation(index)).toBe(1);
		expect(needingLocation(fixtureIndex())).toBe(0);
	});
});

describe('devicePositions', () => {
	it('places every device near its own site, each at a distinct point', () => {
		const index = fixtureIndex();
		const positions = devicePositions(index);
		const sites = sitePositions(index);
		expect(positions.size).toBe(index.topology.devices.length);
		const seen = new Set<string>();
		for (const device of index.topology.devices) {
			const [lon, lat] = positions.get(device.name) ?? [NaN, NaN];
			const [x, y] = sites.get(device.site) ?? [0, 0];
			expect(Math.abs(lon - x)).toBeLessThan(0.02);
			expect(Math.abs(lat - y)).toBeLessThan(0.02);
			seen.add(`${lon},${lat}`);
		}
		expect(seen.size).toBe(positions.size);
	});

	it('puts upper tiers on inner rings', () => {
		const index = fixtureIndex();
		const positions = devicePositions(index);
		const site = sitePositions(index).get('A') ?? [0, 0];
		const distance = (name: string) => apart(positions.get(name) ?? [0, 0], site);
		expect(distance('a-wan-01')).toBeLessThan(distance('a-core-01'));
		expect(distance('a-core-01')).toBeLessThan(distance('a-acc-01'));
	});
});

describe('live properties', () => {
	const AT = '2026-10-27T15:00:00Z';
	const state: NetworkState = {
		source: 'test',
		tunnels: [],
		generated_at: AT,
		positions: [],
		devices: [
			{ device: 'c-wan-01', status: 'up', observed_at: AT, stale: false, reachability: [] },
			{ device: 'c-acc-01', status: 'down', observed_at: AT, stale: false, reachability: [] }
		],
		interfaces: [
			{
				device: 'c-wan-01',
				interface: 'Te1/0/2',
				oper: 'up',
				in_pct: 5,
				out_pct: 30,
				observed_at: AT,
				stale: false
			}
		]
	};

	it('are absent without live state', () => {
		const index = fixtureIndex();
		const props = deviceFeatures(index, devicePositions(index)).features[0]?.properties;
		expect(props).toEqual({ name: 'a-wan-01', label: 'a-wan-01', role: 'wan-edge' });
	});

	it('give devices their health and glyph, and sites their worst health', () => {
		const index = fixtureIndex();
		const live = indexState(state);
		const devices = deviceFeatures(index, devicePositions(index), live).features;
		const byName = Object.fromEntries(devices.map((f) => [f.properties?.['name'], f.properties]));
		expect(byName['c-acc-01']).toMatchObject({ health: 'down', glyph: '×' });
		expect(byName['c-wan-01']).toMatchObject({ health: 'up' });
		expect(byName['c-wan-01']).not.toHaveProperty('glyph');
		const site = siteFeatures(index, live).features.find((f) => f.properties?.['code'] === 'C');
		expect(site?.properties).toMatchObject({ health: 'down', label: 'C · 1 down' });
	});

	it('give way to an impact, which marks only what it touches', () => {
		const index = fixtureIndex();
		const live = indexState(state);
		// c-wan-01 fails, cutting off branch C's switches.
		const impact: Impact = {
			failed: { devices: new Set(['c-wan-01']), links: new Set() },
			cutOff: new Set(['c-acc-01', 'c-acc-02']),
			exposed: new Map(),
			tunnels: new Set()
		};
		const devices = deviceFeatures(index, devicePositions(index), live, impact).features;
		const byName = Object.fromEntries(devices.map((f) => [f.properties?.['name'], f.properties]));
		expect(byName['c-wan-01']).toMatchObject({ impact: 'failed', glyph: '×' });
		// c-acc-01 is down in live state, but here it is cut off, which has no glyph.
		expect(byName['c-acc-01']).toMatchObject({ impact: 'cutoff' });
		expect(byName['c-acc-01']).not.toHaveProperty('glyph');
		expect(byName['a-wan-01']).not.toHaveProperty('impact');
		const site = siteFeatures(index, live, impact).features.find(
			(f) => f.properties?.['code'] === 'C'
		);
		expect(site?.properties).toMatchObject({ impact: 'failed', label: 'C · 3 lost' });
		const lines = linkFeatures(index.topology.links, devicePositions(index), live, impact).features;
		const lost = lines.filter((f) => f.properties?.['impact'] === 'lost');
		expect(lost).toHaveLength(4);
	});

	it('leave load off links with no measurement instead of writing 0', () => {
		const index = fixtureIndex();
		const live = indexState(state);
		const lines = linkFeatures(index.topology.links, devicePositions(index), live).features;
		const byId = Object.fromEntries(lines.map((f) => [f.properties?.['id'], f.properties]));
		expect(byId['c-acc-02:Te1/0/49--c-wan-01:Te1/0/2']).toMatchObject({ health: 'ok', util: 30 });
		const core = byId['a-acc-01:TenGigabitEthernet1/0/49--a-core-01:TenGigabitEthernet1/0/1'];
		expect(core).toMatchObject({ health: 'unmonitored' });
		expect(core).not.toHaveProperty('util');
	});
});

describe('networks on the map', () => {
	const layered = layeredIndex();

	it('labels each site with the transports it has circuits into', () => {
		const sites = siteFeatures(layered).features.map((f) => f.properties);
		expect(sites.find((p) => p?.['code'] === 'C')?.['transports']).toBe('INET');
		expect(sites.find((p) => p?.['code'] === 'B')).not.toHaveProperty('transports');
	});

	it('leaves circuits into a transport out of site pairs, and draws them as stubs', () => {
		expect(sitePairs(layered).map((p) => p.key)).toEqual(
			sitePairs(fixtureIndex()).map((p) => p.key)
		);
		const circuit = layered.links.get('c-wan-01:GigabitEthernet0/0/0--transport:INET')!;
		const [line] = linkFeatures([circuit], devicePositions(layered)).features;
		const [from, to] = line!.geometry.coordinates;
		expect(to).not.toEqual(from);
	});

	it("draws networks' tunnels as arcs, bowing apart between the same sites", () => {
		const arcs = networkArcs(layered, ['grey', 'blue', 'corp']).features;
		expect(arcs.map((a) => a.properties?.['id']).sort()).toEqual([
			'blue|A|C',
			'corp|A|C',
			'corp|B|C',
			'grey|A|C'
		]);
		expect(arcs.find((a) => a.properties?.['id'] === 'grey|A|C')?.properties).toMatchObject({
			network: 'grey',
			tunnel: 'GREY-A-C',
			color: DEPTH_COLOR[1]
		});
		// The middle points of the three arcs between A and C are all apart.
		const middles = arcs
			.filter((a) => String(a.properties?.['id']).endsWith('A|C'))
			.map((a) => JSON.stringify(a.geometry.coordinates[12]));
		expect(new Set(middles).size).toBe(3);
	});

	it('colors arcs by their tunnels with live state, neutral when not reported', () => {
		const live = indexState({
			source: 'test',
			generated_at: '2026-10-27T15:00:00Z',
			positions: [],
			devices: [],
			interfaces: [],
			tunnels: [{ tunnel: 'GREY-A-C', network: 'grey', status: 'down', dynamic: false }]
		});
		const color = (network: string) =>
			networkArcs(layered, [network], live).features[0]?.properties?.['color'];
		expect([color('grey'), color('blue')]).toEqual([TUNNEL_COLOR.down, TUNNEL_COLOR.unknown]);
	});

	it('marks the tunnels a "what if" takes down, all or some of an arc', () => {
		const impact: Impact = {
			failed: { devices: new Set(['c-wan-01']), links: new Set() },
			cutOff: new Set(),
			exposed: new Map(),
			tunnels: new Set(['BLUE-A-C', 'DMVPN:c-wan-01~a-wan-01'])
		};
		const arcs = networkArcs(layered, ['blue', 'grey', 'corp'], null, impact).features;
		const of = (id: string) => arcs.find((a) => a.properties?.['id'] === id)?.properties;
		expect(of('blue|A|C')).toMatchObject({ impact: 'lost', color: IMPACT_COLOR.failed });
		expect(of('corp|A|C')).toMatchObject({ impact: 'lost' });
		expect(of('grey|A|C')).not.toHaveProperty('impact');
		expect(of('grey|A|C')?.['color']).toBe(DEPTH_COLOR[1]);
	});
});

describe('resources on the map', () => {
	// The Internet circuits at A and C get enterprise circuit IDs for resources to name.
	function withResources(resources: Pick<Resource, 'name' | 'circuits' | 'resources'>[]) {
		const t: Topology = structuredClone(layeredFixture);
		const named: Record<string, string> = { 'NO-1': 'A-INET-01', 'NO-2': 'C-INET-01' };
		t.links = t.links.map((l) => {
			const id = named[l.circuit?.carrier_circuit_id ?? ''];
			return l.circuit && id ? { ...l, circuit: { ...l.circuit, enterprise_circuit_id: id } } : l;
		});
		t.resources = resources.map((r) => ({ tags: [], tunnels: [], fabrics: [], ...r }));
		return indexTopology(t);
	}
	// Sites span 19.3 degrees of longitude, from A to B.
	const STEP = 0.03 * (96.8 - 77.5);

	it('places each in the middle of its sites, a step north of any spot taken', () => {
		const index = withResources([
			{ name: 'Access', circuits: ['A-INET-01', 'C-INET-01'], resources: [] },
			{ name: 'Same', circuits: ['C-INET-01'], resources: ['Access'] },
			{ name: 'At A', circuits: ['A-INET-01'], resources: [] },
			{ name: 'Nowhere', circuits: ['nothing'], resources: [] }
		]);
		const at = resourcePositions(index);
		const near = (name: string, lon: number, lat: number) => {
			const [x, y] = at.get(name) ?? [NaN, NaN];
			expect(x).toBeCloseTo(lon, 6);
			expect(y).toBeCloseTo(lat, 6);
		};
		near('Access', (-96.8 - 95.4) / 2, (32.8 + 29.8) / 2);
		// Its sites are Access's (its inner resource's included): above it.
		near('Same', (-96.8 - 95.4) / 2, (32.8 + 29.8) / 2 + STEP);
		// At one site only: just above that site.
		near('At A', -96.8, 32.8 + STEP);
		expect(at.has('Nowhere')).toBe(false);
	});

	it('draws a point for each and a leader to each of its sites, with status when live', () => {
		const index = withResources([
			{ name: 'Access', circuits: ['A-INET-01', 'C-INET-01'], resources: [] }
		]);
		const at = resourcePositions(index);
		const plain = resourceFeatures(index, at).features;
		expect(plain.map((f) => f.properties?.['id']).sort()).toEqual([
			'Access',
			'Access|A',
			'Access|C'
		]);
		const leader = plain.find((f) => f.properties?.['id'] === 'Access|C');
		expect(leader?.geometry.coordinates).toEqual([at.get('Access'), [-95.4, 29.8]]);
		const point = plain.find((f) => f.geometry.type === 'Point');
		expect(point?.properties).toEqual({ id: 'Access', name: 'Access' });

		const report = {
			resources: [{ name: 'Access', status: 'offline', reasons: [], members: [] }]
		} as unknown as StatusReport;
		const live = resourceFeatures(index, at, report).features.find(
			(f) => f.geometry.type === 'Point'
		);
		expect(live?.properties).toMatchObject({ status: 'offline', glyph: '×' });
	});
});
