import { describe, expect, it } from 'vitest';
import type { RiskReport } from './api/risks.ts';
import type { DeviceState, NetworkState } from './api/state.ts';
import LayerDetails from './LayerDetails.svelte';
import { indexState } from './live.ts';
import type { LayerSelection } from './state.svelte.ts';
import { layeredFixture, layeredIndex } from './test-fixture.ts';
import { wordsOf } from './test-render.ts';
import { indexTopology } from './topology.ts';

const RISKS: RiskReport = {
	at: null,
	networks: [
		{
			network: 'blue',
			tunnels: 1,
			more: 0,
			risks: [
				{
					items: [{ kind: 'device', id: 'a-core-01' }],
					tunnels: ['BLUE-A-C'],
					sites: [],
					new: true
				}
			]
		}
	]
};

const AT = '2026-11-07T15:00:00Z';
const device = (name: string, status: DeviceState['status']): DeviceState => ({
	device: name,
	status,
	observed_at: AT,
	stale: false,
	reachability: [{ position: 'west', rtt_ms: 2, loss_pct: 0 }]
});
const tunnel = (
	name: string,
	network: string,
	status: 'up' | 'down'
): NetworkState['tunnels'][number] => ({ tunnel: name, network, status, dynamic: false });

/** Branch C's WAN router is down, and with it its circuit and its tunnels. */
const LIVE = indexState({
	source: 'test',
	generated_at: AT,
	positions: [{ name: 'west', site: 'A' }],
	devices: [device('a-wan-01', 'up'), device('b-wan-01', 'up'), device('c-wan-01', 'down')],
	interfaces: [
		{
			device: 'a-wan-01',
			interface: 'GigabitEthernet0/0/0',
			oper: 'up',
			in_pct: 10,
			out_pct: 40,
			observed_at: AT,
			stale: false
		}
	],
	tunnels: [tunnel('BLUE-A-C', 'blue', 'down'), tunnel('GREY-A-C', 'grey', 'up')]
});

describe('what is down', () => {
	const words = (selection: LayerSelection, live: typeof LIVE | null = LIVE) =>
		wordsOf(LayerDetails, { index: layeredIndex(), selection, live, risks: null });
	/** The words from one on, up to a number of them. */
	const from = (lines: string[], first: string, count: number) =>
		lines.slice(lines.lastIndexOf(first)).slice(0, count);

	it('is counted for a transport, and marked in its list of circuits', () => {
		const inet = { kind: 'transport', id: 'INET' } as const;
		expect(words(inet)).toContain('2 from 2 sites · 1 down');
		expect(
			words(inet)
				.filter((w) => /up|down/i.test(w))
				.slice(1)
		).toEqual(['Up', '× Down']);
		expect(words(inet, null)).toContain('2 from 2 sites');
	});

	it('is marked in the list of tunnels of a network', () => {
		const blue = { kind: 'network', id: 'blue' } as const;
		const row = ['BLUE-A-C', 'A – C', 'black'];
		expect(from(words(blue), 'BLUE-A-C', 4)).toEqual([...row, '× Down']);
		expect(from(words({ kind: 'network', id: 'grey' }), 'GREY-A-C', 4).at(-1)).toBe('Up');
		expect(words(blue, null)).not.toContain('Now');
	});

	it('is marked in the list of tunnels to an external node', () => {
		const topology = structuredClone(layeredFixture);
		topology.tunnels[0]!.b = { external: 'r1-c', peer: '198.51.100.7' };
		const index = indexTopology(topology);
		const selection = { kind: 'external', id: 'r1-c' } as const;
		const lines = wordsOf(LayerDetails, { index, selection, live: LIVE, risks: null });
		const row = ['BLUE-A-C', 'a-wan-01', '198.51.100.7', '× Down'];
		expect(from(lines, 'BLUE-A-C', 4)).toEqual(row);
	});

	it('is marked in the list of members of a fabric', () => {
		const dmvpn = { kind: 'fabric', id: 'DMVPN' } as const;
		const row = ['c-wan-01', 'C', 'spoke', 'Tunnel100'];
		expect(from(words(dmvpn), 'c-wan-01', 5)).toEqual([...row, '× Down']);
		expect(from(words(dmvpn), 'a-wan-01', 5).at(-1)).toBe('Up');
		expect(words(dmvpn, null)).not.toContain('Now');
	});
});

describe('a count in the details', () => {
	const words = (selection: LayerSelection) =>
		wordsOf(LayerDetails, { index: layeredIndex(), selection, live: null, risks: null });

	it('says one tunnel and one fabric, not "1 tunnels"', () => {
		expect(words({ kind: 'network', id: 'blue' })).toContain('2 devices, 0 links, 1 tunnel');
		expect(words({ kind: 'network', id: 'corp' })).toContain('3 devices, 0 links, 1 fabric');
	});

	it('says one site, for the circuits of a transport at one', () => {
		const topology = structuredClone(layeredFixture);
		topology.links = topology.links.filter((l) => !l.id.startsWith('a-wan-01:GigabitEthernet'));
		const selection = { kind: 'transport', id: 'INET' } as const;
		const index = indexTopology(topology);
		expect(wordsOf(LayerDetails, { index, selection, live: null, risks: null })).toContain(
			'1 from 1 site'
		);
	});

	it('keeps a space on each side of the dot, in how a fabric is now', () => {
		// Two spokes, so that they can build a tunnel to each other.
		const topology = structuredClone(layeredFixture);
		const spoke = { device: 'a-core-01', interface: 'Tunnel100', role: 'spoke' } as const;
		topology.fabrics[0]!.members.push(spoke);
		const index = indexTopology(topology);
		const selection = { kind: 'fabric', id: 'DMVPN' } as const;
		expect(wordsOf(LayerDetails, { index, selection, live: LIVE, risks: null })).toContain(
			'All up · 0 spoke to spoke now'
		);
	});
});

describe('shared risk', () => {
	it('keeps a space between New and the name beside it', () => {
		const index = layeredIndex();
		for (const selection of [
			{ kind: 'network', id: 'blue' },
			{ kind: 'tunnel', id: 'BLUE-A-C' }
		] as const) {
			const words = wordsOf(LayerDetails, { index, selection, live: null, risks: RISKS });
			expect(words, selection.kind).toContain('New a-core-01');
		}
	});
});
