/**
 * The colors of theme.svelte.ts in each shared theme, as they come out of
 * static/themes: words must read, marks must show, and what only color tells
 * apart must stay apart, for normal sight and for red-green color blindness.
 * The themes check their own colors and one another; this holds the ones
 * Sunstone adds, and the pairs that only Sunstone draws together.
 */
import { readFileSync } from 'node:fs';
import { expect, test, vi } from 'vitest';

type Rgb = [number, number, number];
/** Least distance, OKLab × 100: for normal sight, and for red-green color blindness. */
type Apart = [normal: number, blind: number];

const WORDS = 4.5; // WCAG 2.2, 1.4.3
const MARK = 3; // WCAG 2.2, 1.4.11
/** Things only color tells apart. */
const COLOR_ONLY: Apart = [15, 8];
/** Things a glyph, a dash, or a place tells apart too. */
const WITH_A_MARK: Apart = [12, 6];
/** What is drawn over lines, thicker or with all the rest faded. */
const OVER: Apart = [8, 6];
/** Neighbors on the scale of link load. */
const STEP: Apart = [9, 9];

const css = readFileSync(new URL('../../static/themes/themes.css', import.meta.url), 'utf8');
const THEMES = [...css.matchAll(/^\[data-theme="(\w+)"\] \{\n([\s\S]*?)\n\}/gm)].map(
	([, id = '', body = '']) => ({
		id,
		values: new Map([...body.matchAll(/^ {2}(--[\w-]+): (.*);$/gm)].map((m) => [m[1], m[2]]))
	})
);

// Stand in for the page: a theme at a time.
let page = THEMES[0]!;
const valueOf = (name: string): string => page.values.get(name) ?? '';
const isDark = (): boolean => valueOf('--color-scheme') === 'dark';
vi.stubGlobal(
	'window',
	Object.assign(new EventTarget(), {
		theme: {
			get dark() {
				return isDark();
			}
		}
	})
);
vi.stubGlobal('document', { documentElement: null });
vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: valueOf }));
const colors = await import('./theme.svelte.ts');
const { COLOR, DEPTH_COLOR, HEALTH_COLOR, ROLE_COLOR, SERIES_COLOR, utilBands } = colors;

function show(theme: (typeof THEMES)[number]): void {
	page = theme;
	window.dispatchEvent(new Event('themechange'));
}

/** Red, green, and blue, linear, from 0 to 1. */
function linear(color: string): Rgb {
	expect(color).toMatch(/^#[0-9a-f]{6}$/);
	return [1, 3, 5].map((i) => {
		const c = parseInt(color.slice(i, i + 2), 16) / 255;
		return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
	}) as Rgb;
}

const mix = (row: Rgb, c: Rgb): number => row[0] * c[0] + row[1] * c[1] + row[2] * c[2];

function contrast(a: string, b: string): number {
	const [x, y] = [a, b].map((c) => mix([0.2126, 0.7152, 0.0722], linear(c)) + 0.05) as [
		number,
		number
	];
	return Math.max(x, y) / Math.min(x, y);
}

// Machado, Oliveira, and Fernandes (2009), severity 1.0, on linear RGB.
const BLIND: Rgb[][] = [
	[
		[0.152286, 1.052583, -0.204868],
		[0.114503, 0.786281, 0.099216],
		[-0.003882, -0.048116, 1.051998]
	],
	[
		[0.367322, 0.860646, -0.227968],
		[0.280085, 0.672501, 0.047413],
		[-0.01182, 0.04294, 0.968881]
	]
];

function oklab(c: Rgb): Rgb {
	const lms: Rgb = [
		Math.cbrt(mix([0.4122214708, 0.5363325363, 0.0514459929], c)),
		Math.cbrt(mix([0.2119034982, 0.6806995451, 0.1073969566], c)),
		Math.cbrt(mix([0.0883024619, 0.2817188376, 0.6299787005], c))
	];
	return [
		mix([0.2104542553, 0.793617785, -0.0040720468], lms),
		mix([1.9779984951, -2.428592205, 0.4505937099], lms),
		mix([0.0259040371, 0.7827717662, -0.808675766], lms)
	];
}

/** How far apart two colors look: for normal sight, and at worst for red-green color blindness. */
function distance(a: string, b: string): Apart {
	const [p, q] = [linear(a), linear(b)];
	const gap = (x: Rgb, y: Rgb) => {
		const [s, t] = [oklab(x), oklab(y)];
		return 100 * Math.hypot(s[0] - t[0], s[1] - t[1], s[2] - t[2]);
	};
	const seen = (c: Rgb, matrix: Rgb[]) =>
		matrix.map((row) => Math.min(1, Math.max(0, mix(row, c)))) as Rgb;
	return [gap(p, q), Math.min(...BLIND.map((m) => gap(seen(p, m), seen(q, m))))];
}

/** What is too faint, for a message that says by how much. */
function faint(colors: Record<string, string>, grounds: string[], least: number): string[] {
	return Object.entries(colors).flatMap(([name, color]) =>
		grounds
			.map((g) => ({ g, ratio: contrast(color, g) }))
			.filter(({ ratio }) => ratio < least)
			.map(({ g, ratio }) => `${name} ${color} on ${g}: ${ratio.toFixed(2)}, not ${least}`)
	);
}

/** Which pairs of two groups, or within one, are too close, for a message that says by how much. */
function close(a: Record<string, string>, least: Apart, b?: Record<string, string>): string[] {
	return Object.entries(a).flatMap(([x, p]) =>
		Object.entries(b ?? a)
			.filter(([y]) => b || x < y)
			.map(([y, q]) => ({ y, q, apart: distance(p, q) }))
			.filter(({ apart }) => apart[0] < least[0] || apart[1] < least[1])
			.map(
				({ y, q, apart }) =>
					`${x} ${p} and ${y} ${q}: ${apart.map((d) => d.toFixed(1)).join('/')}, not ${least.join('/')}`
			)
	);
}

const status = () => {
	const { up, degraded, down } = HEALTH_COLOR;
	return { up, degraded, down };
};
const roles = () => ({ ...ROLE_COLOR });
const load = () => Object.fromEntries(utilBands().map(([from, color]) => [`load ${from}%`, color]));
const depths = () => Object.fromEntries(DEPTH_COLOR.map((color, i) => [`depth ${i + 1}`, color]));
const grounds = () => [COLOR.background, COLOR.box, COLOR.land];

test('every theme is checked', () => {
	const seven = ['light', 'dark', 'america', 'energy', 'federal', 'military', 'texas'];
	expect(THEMES.map((t) => t.id)).toEqual(expect.arrayContaining(seven));
});

test.each(THEMES)('$id: every color is one', (theme) => {
	show(theme);
	const { IMPACT_COLOR, LINK_COLOR, TUNNEL_COLOR } = colors;
	const all = { ...COLOR, ...HEALTH_COLOR, ...IMPACT_COLOR, ...LINK_COLOR, ...TUNNEL_COLOR };
	expect(Object.entries(all).filter(([, color]) => !/^#[0-9a-f]{6}$/.test(color))).toEqual([]);
});

test.each(THEMES)('$id: words read, and marks show', (theme) => {
	show(theme);
	const { text, muted, wan, needsLocation, selected, path, drift } = COLOR;
	expect(faint({ text, muted, wan, needsLocation, ...roles() }, grounds(), WORDS)).toEqual([]);
	const marks = { selected, path, drift, ...status(), ...depths(), noData: HEALTH_COLOR.nodata };
	expect(faint(marks, grounds(), MARK)).toEqual([]);
	// The lowest load is meant to sit back, and still shows.
	expect(faint(load(), grounds(), 2)).toEqual([]);
});

/** A color as a style writes it, from the theme's names: one of them, or a mix of two. */
function written(style: string): string {
	const [a = '', b = a] = [...style.matchAll(/var\((--[\w-]+)\)/g)].map((m) => valueOf(m[1]!));
	const share = Number(/([\d.]+)%/.exec(style)?.[1] ?? 100) / 100;
	const part = (color: string, i: number) => parseInt(color.slice(i, i + 2), 16);
	const mixed = [1, 3, 5].map((i) => Math.round(part(a, i) * share + part(b, i) * (1 - share)));
	return `#${mixed.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
}

test.each(THEMES)('$id: the word for each health reads, and healthy is blue', (theme) => {
	show(theme);
	const inks = Object.fromEntries(
		Object.entries(colors.HEALTH_INK).map(([health, style]) => [health, written(style)])
	);
	const behind = ['--page', '--surface', '--surface-alt', '--fill-selected'].map(valueOf);
	expect(faint(inks, behind, WORDS)).toEqual([]);
	const [red, green, blue] = linear(inks.up!);
	expect(blue).toBeGreaterThan(green);
	expect(green).toBeGreaterThan(red);
});

test.each(THEMES)('$id: what only color tells apart stays apart', (theme) => {
	show(theme);
	expect(close(roles(), COLOR_ONLY)).toEqual([]);
	expect(close(depths(), COLOR_ONLY)).toEqual([]);
	expect(close({ wan: COLOR.wan }, WITH_A_MARK, depths())).toEqual([]);
	const [first, second] = SERIES_COLOR;
	expect(close({ first, second }, COLOR_ONLY)).toEqual([]);
	const bands = utilBands();
	for (const [i, [from, color]] of bands.slice(1).entries()) {
		const [below, under] = bands[i]!;
		expect(close({ [from]: color, [below]: under }, STEP)).toEqual([]);
	}
});

test.each(THEMES)('$id: status is not taken for anything beside it', (theme) => {
	show(theme);
	const { selected, path, drift, needsLocation } = COLOR;
	expect(close(status(), WITH_A_MARK)).toEqual([]);
	const [a, b] = SERIES_COLOR;
	expect(close({ a, b, drift, needsLocation }, WITH_A_MARK, status())).toEqual([]);
	const lines = { ...status(), ...load(), ...depths(), wan: COLOR.wan, drift };
	expect(close({ selected, path }, OVER, lines)).toEqual([]);
	expect(close({ selected, path }, WITH_A_MARK)).toEqual([]);
});
