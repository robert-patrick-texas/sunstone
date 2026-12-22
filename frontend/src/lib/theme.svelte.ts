/**
 * The colors of the theme on the page, for what is drawn from code. MapLibre
 * and Cytoscape take colors as values, not CSS variables, so each color here
 * is worked out when it is read: a template or an effect that reads one runs
 * again when the theme changes.
 *
 * A color is an element of the shared themes, by its name (static/themes),
 * or Sunstone's own, for light themes and for dark ones. This is the one
 * place either is written. `theme-colors.test.ts` checks them in every theme,
 * for normal sight and for red-green color blindness: the comments say which
 * must be told apart.
 */
import type { Role } from './api/topology.ts';
import type { DeviceImpact } from './impact.ts';
import type { DeviceHealth } from './live.ts';

type Color = string | readonly [light: string, dark: string];

/** The theme on the page: dark or light, and the elements of it read so far. */
let look = $state.raw(current());

function current(): { dark: boolean; read: Map<string, string> } {
	// Unit tests have no page: there, an element's color is its name.
	return { dark: typeof window === 'undefined' || window.theme.dark, read: new Map() };
}

if (typeof window !== 'undefined') {
	window.addEventListener('themechange', () => (look = current()));
}

function colorOf(color: Color): string {
	const { dark, read } = look;
	const name = typeof color === 'string' ? color : color[dark ? 1 : 0];
	if (!name.startsWith('--') || typeof document === 'undefined') return name;
	let value = read.get(name);
	if (value === undefined) {
		value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
		read.set(name, value);
	}
	return value;
}

/** The same object or list, each color worked out for the theme on the page when it is read. */
function themed<const T extends Record<string, Color> | readonly Color[]>(
	colors: T
): { readonly [K in keyof T]: string } {
	const live = Array.isArray(colors) ? [] : {};
	for (const [key, color] of Object.entries(colors)) {
		Object.defineProperty(live, key, { enumerable: true, get: () => colorOf(color) });
	}
	return live as { readonly [K in keyof T]: string };
}

/** Whether the theme on the page is a dark one. */
export function isDark(): boolean {
	return look.dark;
}

// Status. Healthy is blue, not green: green and red are hard to tell apart
// with red-green color blindness. Down, degraded, and no-data devices also
// carry a glyph, so color is never the only cue. The light themes' own amber
// is a brown, made for words: too near their red for lines that only color
// tells apart, so there amber is Sunstone's.
const UP = '--series-in';
const DEGRADED = ['#a86a00', '--edge-attention'] as const;
const DOWN = '--edge-error';

/** Circuits and sites: amber too, but never drawn with live state's. */
const WAN = ['#8f5400', '#f5a623'] as const;

// Only color tells the roles apart on a diagram.
export const ROLE_COLOR: Readonly<Record<Role, string>> = themed({
	'wan-edge': ['#7a1f8f', '#e27bc8'],
	core: ['#a04a0c', '#f78c6c'],
	distribution: ['#1f5fd6', '#82aaff'],
	access: ['#0c6b63', '#7fdbca']
});

export const COLOR = themed({
	background: '--page',
	/** The land of the map's own styles, positron and dark: around labels on the map. */
	land: ['#f2f3f0', '#0c0c0c'],
	text: '--ink',
	muted: '--ink-muted',
	site: WAN,
	/** Inside a site's box or frame, a cloud, and a fabric. */
	box: '--surface',
	/** Around a site's frame, and the rings that count hops. */
	groupBorder: '--chart-axis',
	wan: WAN,
	lan: '--edge-control',
	// Drawn over everything else, so apart from all of it, and from each other.
	selected: ['--ink', '#ffe066'],
	path: ['#00506e', '#4dd0e1'],
	/** The border of anything outside the boundary: transports and external nodes. */
	outside: '--edge-neutral',
	/**
	 * Discovery against the documentation: cables seen but not documented
	 * (dashed) and documented links not seen as documented (dotted). Clear of
	 * the status colors, and never shown with a chart, which has it too.
	 */
	drift: '--series-4',
	/** What the map marks a site that needs a location with: a color no status uses. */
	needsLocation: ['#94007a', '#ff79c6']
});

export const HEALTH_COLOR: Readonly<Record<DeviceHealth, string>> = themed({
	up: UP,
	degraded: DEGRADED,
	down: DOWN,
	nodata: '--edge-neutral',
	unmonitored: '--edge-control'
});

/**
 * The same for words, which need more contrast than a mark does. Healthy is its
 * mark's blue with ink in it: a link is not blue in every theme.
 */
export const HEALTH_INK: Readonly<Record<DeviceHealth, string>> = {
	up: `color-mix(in srgb, var(${UP}) 70%, var(--ink))`,
	degraded: 'var(--ink-attention)',
	down: 'var(--ink-error)',
	nodata: 'var(--ink-neutral)',
	unmonitored: 'var(--ink-muted)'
};

export const HEALTH_GLYPH: Record<DeviceHealth, string> = {
	up: '',
	degraded: '!',
	down: '×',
	nodata: '?',
	unmonitored: ''
};

// Impact reuses the status colors: red for lost, amber for one failure away
// from lost. A failed device is filled and marked ×, a cut-off one is a red
// outline, so the cause stands out from what it takes down with it.
export const IMPACT_COLOR: Readonly<Record<DeviceImpact, string>> = themed({
	failed: DOWN,
	cutoff: DOWN,
	exposed: DEGRADED
});

export const IMPACT_GLYPH: Record<DeviceImpact, string> = { failed: '×', cutoff: '', exposed: '!' };

// Lines in history charts, such as round trip from each monitoring position.
// Violet and green stay clear of the status colors and of each other; every
// line is also labeled.
export const SERIES_COLOR = themed(['--series-4', '--series-3']);

export const LINK_COLOR = themed({ nodata: '--edge-neutral', unmonitored: '--chart-axis' });

// Link load: from this percent up, this color. One blue ramp, each step
// further from the background, then status amber and red. Only color tells
// the bands apart.
const LOAD_COLOR = themed({
	0: ['#6596dc', '#184f95'],
	20: ['#3b76cc', '#256abf'],
	40: ['#1c55a6', '#3987e5'],
	60: ['#0b346c', '#6da7ec'],
	80: DEGRADED,
	95: DOWN
});

type Band = [from: number, color: string];

/** Link load bands, lowest first: the percent each starts at, and its color. */
export function utilBands(): [Band, ...Band[]] {
	return Object.entries(LOAD_COLOR).map(([from, color]) => [Number(from), color]) as [
		Band,
		...Band[]
	];
}

/**
 * Color for a link load.
 *
 * @param pct - Percent of capacity.
 * @returns The color of the band it falls in.
 */
export function utilColor(pct: number): string {
	const bands = utilBands();
	return (bands.findLast(([from]) => pct >= from) ?? bands[0])[1];
}

// Named networks are colored by how deep they sit, not by name: networks
// over the circuits, over those, and three or more deep. The theme's chart
// lines tell all three apart, and from the circuits' amber. Tunnels are
// always dashed and labeled with their network, and take status colors
// while live state is shown.
export const DEPTH_COLOR = themed(['--series-3', '--series-4', '--series-out']);

/** Tunnels by health while live state is shown, as devices are colored; neutral when not reported. */
export const TUNNEL_COLOR: Readonly<Record<'up' | 'down' | 'partial' | 'unknown', string>> = themed(
	{
		up: UP,
		down: DOWN,
		partial: DEGRADED,
		unknown: '--edge-control'
	}
);

/**
 * A named network's color.
 *
 * @param depth - How many networks are under it.
 * @returns Its depth's color; the circuits themselves (depth 0) take the WAN color.
 */
export function depthColor(depth: number): string {
	if (depth <= 0) return COLOR.wan;
	return DEPTH_COLOR[Math.min(depth, DEPTH_COLOR.length) - 1] ?? COLOR.wan;
}
