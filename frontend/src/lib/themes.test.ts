/**
 * The shared themes. The copy in `static/themes` is as it came; and in every
 * theme, each color the page's own styles put on another can be read there. The
 * pairs come from the stylesheets themselves, so a new rule is tested as it is.
 */
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const frontend = new URL('../../', import.meta.url);
const read = (path: string) => readFileSync(new URL(path, frontend), 'utf8');
const list = (path: string) =>
	readdirSync(new URL(path, frontend), { recursive: true, encoding: 'utf8' });

describe('the copied files', () => {
	it('are the ones their sums name, and nothing else', () => {
		const sums = new Map(
			read('static/themes/SHA256SUMS')
				.trim()
				.split('\n')
				.map((line) => line.split('  ').reverse() as [string, string])
		);
		const found = list('static/themes').filter((f) => f !== 'SHA256SUMS' && f !== 'SOURCE');
		expect(found.sort()).toEqual([...sums.keys()].sort());
		for (const [name, sum] of sums) {
			const bytes = readFileSync(new URL(`static/themes/${name}`, frontend));
			expect(createHash('sha256').update(bytes).digest('hex'), name).toBe(sum);
		}
	});
});

/** A color as red, green, blue (0 to 255), and how opaque it is (0 to 1). */
type Color = [number, number, number, number];
type Values = Map<string, string>;

interface Rule {
	/** The file and the selector, to name in a failure. */
	where: string;
	sets: Values;
}

/** The rules of a stylesheet, those inside `@media` too, but for paper's. */
function rules(file: string, css: string): Rule[] {
	const plain = css
		.replace(/\/\*[\s\S]*?\*\//g, '')
		.replace(/@media print\s*\{([^{}]*\{[^{}]*\})*\s*\}/g, '');
	return [...plain.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector = '', body = '']) => ({
		where: `${file} ${selector.trim().replace(/\s+/g, ' ')}`,
		sets: new Map(
			body
				.split(';')
				.filter((d) => d.includes(':'))
				.map((d) => [d.slice(0, d.indexOf(':')).trim(), d.slice(d.indexOf(':') + 1).trim()])
		)
	}));
}

/** Every theme's variables, by its id. */
const themes = new Map(
	[...read('static/themes/themes.css').matchAll(/\[data-theme="(\w+)"\] \{([^}]*)\}/g)].map(
		([, id = '', body = '']) => [id, rules(id, `x {${body}}`)[0]!.sets]
	)
);

const components = list('src')
	.filter((file) => file.endsWith('.svelte'))
	.map((file) => [file, read(`src/${file}`)] as const);

/** What the page's own styles say: `app.css`, and the style block of each component. */
const own = [
	...rules('app.css', read('src/app.css')),
	...components.flatMap(([file, text]) =>
		rules(file, /<style>([\s\S]*)<\/style>/.exec(text)?.[1] ?? '')
	)
];

/** Variables a component sets on an element, as `style:--c={…}`: colors worked out in code. */
const fromCode = new Set(
	components.flatMap(([, text]) => [...text.matchAll(/style:(--[\w-]+)=/g)].map((m) => m[1]))
);

/**
 * Work out a color in a theme.
 *
 * @param text - The color as a rule writes it.
 * @param values - The theme's variables.
 * @returns The color, or null for what is none, such as `inherit`, or comes from code.
 */
function color(text: string, values: Values): Color | null {
	const variable = /^var\((--[\w-]+)\)$/.exec(text)?.[1];
	if (variable) {
		if (fromCode.has(variable)) return null;
		const value = values.get(variable);
		if (value === undefined) throw new Error(`No theme gives ${variable}`);
		return color(value, values);
	}
	if (text === 'transparent') return [0, 0, 0, 0];
	const hex = /^#([0-9a-f]{6})$/i.exec(text)?.[1];
	if (hex) return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16)).concat(1) as Color;
	const rgb = /^rgba?\(([^()]*)\)$/
		.exec(text)?.[1]
		?.split(/[\s,/]+/)
		.map(Number);
	if (rgb) return [rgb[0]!, rgb[1]!, rgb[2]!, rgb[3] ?? 1];
	const mix = /^color-mix\(in srgb, (.+) ([\d.]+)%, (.+)\)$/.exec(text);
	if (mix) {
		const [a, b] = [color(mix[1]!, values), color(mix[3]!, values)];
		if (a && b) return mixed(a, b, Number(mix[2]) / 100);
	}
	return null;
}

/** A share of one color and the rest of another, as `color-mix` in sRGB does. */
function mixed(a: Color, b: Color, share: number): Color {
	const alpha = a[3] * share + b[3] * (1 - share);
	const part = (i: 0 | 1 | 2) => alpha && (a[i] * a[3] * share + b[i] * b[3] * (1 - share)) / alpha;
	return [part(0), part(1), part(2), alpha];
}

/** What is seen of a color over an opaque one. */
const over = (top: Color, under: Color): Color => mixed([top[0], top[1], top[2], 1], under, top[3]);

function luminance(c: Color): number {
	const [r, g, b] = c.map((v) => {
		const s = v / 255;
		return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
	}) as Color;
	return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** WCAG's contrast, from 1 to 21, of a color as seen on an opaque one. */
function contrast(top: Color, under: Color): number {
	const [a, b] = [luminance(over(top, under)), luminance(under)];
	return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

describe('contrast', () => {
	it('is worked out as WCAG does', () => {
		expect(contrast([0, 0, 0, 1], [255, 255, 255, 1])).toBeCloseTo(21);
		expect(contrast([118, 118, 118, 1], [255, 255, 255, 1])).toBeCloseTo(4.54, 2);
		expect(contrast([0, 0, 0, 0], [255, 255, 255, 1])).toBeCloseTo(1);
	});
});

/** What words stand on where their own rule names no background, and what edges are seen against. */
const GROUNDS = ['var(--page)', 'var(--surface)', 'var(--surface-alt)'];
/** Hairlines and axes: they part or measure what stands apart without them. */
const FAINT = ['var(--border)', 'var(--chart-axis)'];
/** A color written out, rather than taken from the theme. */
const WRITTEN = /#[0-9a-f]{3,8}\b|\b(rgb|hsl)a?\(/i;

/** Each color of a rule that is too faint on what is behind it: words, 4.5 to 1; edges, 3 to 1. */
function faint({ where, sets }: Rule, values: Values): string[] {
	const grounds = GROUNDS.map((g) => color(g, values)!);
	const check = (text: string, behind: Color[], least: number): string[] => {
		const top = color(text, values);
		if (!top || top[3] === 0) return [];
		const found = Math.min(...behind.map((b) => contrast(top, b)));
		return found < least ? [`${where}: ${text} is ${found.toFixed(2)}, not ${least}`] : [];
	};
	return [...sets].flatMap(([property, value]) => {
		if (property === 'color') {
			const behind = sets.get('background') ?? 'none';
			const fill = color(behind, values);
			// On a fill from code or from another rule, such as a device's health: the colors
			// that code gives are tested with it.
			if (!fill && (behind.startsWith('var(') || GROUNDS.includes(value))) return [];
			return check(value, fill ? grounds.map((g) => over(fill, g)) : grounds, 4.5);
		}
		if (!/^(border|outline)\b/.test(property)) return [];
		const edge = /var\(--[\w-]+\)|color-mix\(.+\)/.exec(value)?.[0];
		return edge && !FAINT.includes(edge) ? check(edge, grounds, 3) : [];
	});
}

describe("the page's own styles", () => {
	it('take every color from the theme', () => {
		const written = own.flatMap(({ where, sets }) =>
			[...sets]
				.filter(([property, value]) => !property.endsWith('shadow') && WRITTEN.test(value))
				.map(([property, value]) => `${where}: ${property}: ${value}`)
		);
		expect(written).toEqual([]);
	});

	it.each([...themes])('name only what is there in %s', (_, values) => {
		// A name no one gives draws nothing, and says nothing.
		const unknown = own.flatMap(({ where, sets }) =>
			[...[...sets.values()].join(' ').matchAll(/var\((--[\w-]+)/g)]
				.map((m) => m[1]!)
				.filter((name) => !values.has(name) && !fromCode.has(name))
				.map((name) => `${where}: ${name}`)
		);
		expect(unknown).toEqual([]);
	});

	it.each([...themes])('can be read in %s', (_, values) => {
		expect(own.flatMap((rule) => faint(rule, values))).toEqual([]);
	});

	it('fade no words', () => {
		// The test above does not see what a rule fades. These are a mark, an answer that a
		// newer one is about to replace, a line, and a dot.
		const faded = own.filter(({ sets }) => {
			const opacity = Number(sets.get('opacity') ?? 1);
			return opacity > 0 && opacity < 1;
		});
		expect(faded.map(({ where }) => where).sort()).toEqual([
			'lib/ProblemsPanel.svelte .handled i',
			'lib/RuleForm.svelte .waiting',
			'lib/TimeChart.svelte .cross',
			'routes/+page.svelte 50%'
		]);
	});
});
