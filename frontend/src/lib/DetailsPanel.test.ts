import { afterEach, describe, expect, it } from 'vitest';
import type { ComponentProps } from 'svelte';
import type { NetworkImpact, Problem } from './api/analysis.ts';
import type { StatusReport } from './api/status.ts';
import DetailsPanel from './DetailsPanel.svelte';
import type { Impact } from './impact.ts';
import { indexState } from './live.ts';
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

describe('a link with planned work open on it', () => {
	it('says so beside its state', () => {
		const at = '2026-12-15T16:30:00Z';
		const id = 'a-wan-01:Gi1/0/1--c-wan-01:Gi1/0/1';
		ui.selection = { kind: 'links', ids: [id] };
		const live = indexState({
			source: 'test',
			generated_at: at,
			positions: [],
			interfaces: [],
			tunnels: [],
			devices: [
				{ device: 'c-wan-01', status: 'down', observed_at: at, stale: false, reachability: [] }
			]
		});
		const window = {
			id: 'w1',
			title: 'Power work',
			start: '2026-12-15T16:00:00Z',
			end: '2026-12-15T17:00:00Z',
			targets: [{ kind: 'device' as const, id: 'c-wan-01' }],
			note: '',
			by: 'Pat',
			saved_at: at
		};
		const lines = words({ live, windows: [window] });
		expect(lines.find((l) => l.includes('Down'))).toContain('Planned: Power work');
		expect(words({ live }).join(' ')).not.toContain('Planned');
	});
});

describe('a problem', () => {
	const NETWORKS = [null, ...NAMED].map((network): NetworkImpact => ({
		network,
		before: 'operational',
		after: standing(network),
		tunnels: 0,
		tunnels_lost: [],
		links_lost: [],
		sites_lost: []
	}));
	const problem: Problem = {
		id: 'outage:c-wan-01',
		kind: 'outage',
		title: 'c-wan-01 down',
		detail: '',
		target: { kind: 'device', id: 'c-wan-01' },
		impact: null,
		lost: 1,
		exposed: 0,
		planned: [],
		ack: null,
		team: null,
		urgency: 'high',
		priority: 'medium',
		paging: null,
		just_began: false,
		networks: NETWORKS,
		began: null
	};
	const span = { at: '2026-12-15T16:30:00Z', since: '2026-12-14T16:30:00Z', wrong: {} };

	it('says since when and its priority under its name', () => {
		const lines = words({ problem, span });
		expect(lines[lines.indexOf('c-wan-01 down') + 1]).toBe('For more than 24 h · Medium priority');
	});

	it('says so when what the core cannot reach answers all the same', () => {
		const live = indexState({
			source: 'test',
			generated_at: span.at,
			positions: [],
			interfaces: [],
			tunnels: [],
			devices: [
				{
					device: 'c-wan-01',
					status: 'up',
					observed_at: span.at,
					stale: false,
					reachability: []
				}
			]
		});
		const cut: Impact = {
			failed: { devices: new Set(), links: new Set() },
			cutOff: new Set(['c-wan-01']),
			exposed: new Map(),
			tunnels: new Set()
		};
		const lines = words({ problem: { ...problem, impact: cut }, impact: cut, span, live });
		expect(lines).toContain(
			'It answers the collectors, but every documented path to it from the core is down.'
		);
	});

	it('lists the first five networks that fixing it brings back, and offers the rest', () => {
		const lines = words({ problem, span });
		expect(counted(lines, 'Networks')).toBe('Networks (6)');
		expect(NAMED.filter((name) => lines.includes(name))).toHaveLength(4);
		expect(lines).toContain('Show all 6');
		expect(words({ problem: { ...problem, networks: NETWORKS.slice(0, 5) }, span })).not.toContain(
			'Show all 5'
		);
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
