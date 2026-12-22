import { afterEach, describe, expect, it } from 'vitest';
import type { ComponentProps } from 'svelte';
import type { NetworkImpact } from './api/analysis.ts';
import type { StatusReport } from './api/status.ts';
import DetailsPanel from './DetailsPanel.svelte';
import type { Impact } from './impact.ts';
import { shortestPaths } from './paths.ts';
import { ui } from './state.svelte.ts';
import { layeredIndex, standing } from './test-fixture.ts';
import { wordsOf } from './test-render.ts';

const NAMED = ['black', 'blue', 'corp', 'grey', 'red'];
const REPORT: StatusReport = {
	at: '2026-11-07T15:00:00Z',
	whole: standing(null),
	networks: NAMED.map((name) => standing(name)),
	resources: []
};

/** What the panel says, for whatever is selected or failed in `ui`. */
const words = (props: Partial<ComponentProps<typeof DetailsPanel>> = {}): string[] =>
	wordsOf(DetailsPanel, {
		index: layeredIndex(),
		path: null,
		impact: null,
		problem: null,
		whatIfProblem: null,
		windows: [],
		onchange: () => {},
		live: null,
		oncall: null,
		ownership: null,
		comparison: null,
		changes: [],
		incidents: [],
		...props
	});

/** The number in a heading such as "Networks (9)". */
const counted = (lines: string[], heading: string): string | undefined =>
	lines.find((l) => l.startsWith(`${heading} (`));

afterEach(() => {
	ui.selection = null;
	ui.whatIf = [];
});

describe('the title of a connection', () => {
	const title = (...ids: string[]) => {
		ui.selection = { kind: 'links', ids };
		return words().slice(0, 3);
	};
	const cable = 'c-acc-01:Te1/0/49--c-wan-01:Te1/0/1';
	const circuit = 'a-wan-01:GigabitEthernet0/0/0--transport:INET';

	it('names both ends', () => {
		expect(title(cable)).toEqual(['×', 'Link', 'c-wan-01 – c-acc-01']);
		expect(title(circuit)).toEqual(['×', 'Link', 'a-wan-01 – INET']);
	});

	it('counts several', () => {
		expect(title(cable, circuit).slice(0, 2)).toEqual(['×', '2 links']);
	});
});

describe('a path', () => {
	it('of one link says "1 hop"', () => {
		const path = shortestPaths(layeredIndex(), 'c-wan-01', 'c-acc-01');
		expect(words({ path })).toContain('1 hop by link count · one path');
	});
});

describe('the count of the networks', () => {
	it('is the count of the rows under it, the whole network among them', () => {
		ui.selection = { kind: 'site', id: 'A' };
		const live = words({ status: REPORT });
		const rows = ['Enterprise', ...NAMED].filter((name) => live.includes(name));
		expect(rows).toContain('Enterprise');
		expect(counted(live, 'Networks')).toBe(`Networks (${rows.length})`);
		// Without live state there is no row for the whole.
		const documented = words();
		expect(documented).not.toContain('Enterprise');
		expect(counted(documented, 'Networks')).toBe(`Networks (${rows.length - 1})`);
	});

	it('is the count of the rows of a "what if" too', () => {
		ui.whatIf = [{ kind: 'device', id: 'c-wan-01' }];
		const impact: Impact = {
			failed: { devices: new Set(['c-wan-01']), links: new Set() },
			cutOff: new Set(),
			exposed: new Map(),
			tunnels: new Set()
		};
		const whatIfNetworks = [null, 'black', 'blue'].map((network): NetworkImpact => ({
			network,
			before: 'operational',
			after: standing(network),
			tunnels: 0,
			tunnels_lost: [],
			links_lost: [],
			sites_lost: []
		}));
		expect(counted(words({ impact, whatIfNetworks }), 'Networks')).toBe('Networks (3)');
	});
});
