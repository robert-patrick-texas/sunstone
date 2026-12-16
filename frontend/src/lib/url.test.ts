import { describe, expect, it } from 'vitest';
import { fixtureIndex, layeredFixture, layeredIndex } from './test-fixture.ts';
import { indexTopology } from './topology.ts';
import {
	DEFAULT_DWELL_S,
	fromQuery,
	movesOn,
	readable,
	readAnyItem,
	readItem,
	toQuery,
	writeItem,
	type Shared
} from './url.ts';

const CIRCUIT = 'a-wan-01:Gi1/0/1--c-wan-01:Gi1/0/1';

const OPENING: Shared = {
	view: 'geo',
	selection: null,
	networks: [],
	live: false,
	at: null,
	zone: null,
	path: null,
	whatIf: [],
	problem: null,
	topo: { scope: 'network', hops: 2, layout: 'force', grouped: true, center: null },
	expanded: [],
	camera: null,
	wall: null,
	discovery: false,
	handover: null,
	incident: null
};

describe('toQuery and fromQuery', () => {
	const index = fixtureIndex();

	it('leave out everything that is as Sunstone opens', () => {
		expect(toQuery(OPENING, index).toString()).toBe('');
		expect(fromQuery(new URLSearchParams(''), index)).toEqual({});
	});

	it('carry a replayed problem in a topology neighborhood there and back', () => {
		const shared: Shared = {
			...OPENING,
			view: 'topology',
			selection: { kind: 'links', ids: [CIRCUIT] },
			live: true,
			at: '2026-10-27T14:05:00.000Z',
			problem: `down:${CIRCUIT}`,
			path: { from: 'a-acc-01', to: 'c-acc-02' },
			whatIf: [
				{ kind: 'site', id: 'C' },
				{ kind: 'device', id: 'b-wan-01' }
			],
			topo: {
				scope: 'neighborhood',
				hops: 3,
				layout: 'radial',
				grouped: false,
				center: { kind: 'device', id: 'c-wan-01' }
			},
			expanded: ['A', 'C'],
			wall: { dwell: 30 }
		};
		const q = toQuery(shared, index);
		expect(q.get('select')).toBe(`links:${CIRCUIT}`);
		expect(q.getAll('fail')).toEqual(['site:C', 'device:b-wan-01']);
		expect(fromQuery(new URLSearchParams(q.toString()), index)).toEqual({
			view: 'topology',
			selection: shared.selection,
			live: true,
			at: shared.at,
			problem: shared.problem,
			path: shared.path,
			whatIf: shared.whatIf,
			topo: shared.topo,
			expanded: ['A', 'C'],
			wall: { dwell: 30 }
		});
	});

	it('write every site expanded as all, and the map camera only for the map', () => {
		const all = { ...OPENING, view: 'hierarchy' as const, expanded: ['A', 'B', 'C'] };
		expect(toQuery(all, index).get('expanded')).toBe('all');
		expect(fromQuery(new URLSearchParams('expanded=all'), index).expanded).toEqual(['A', 'B', 'C']);
		const map = { ...OPENING, camera: { lon: -96.79701, lat: 32.77671, zoom: 13.456 } };
		expect(toQuery(map, index).get('map')).toBe('-96.7970,32.7767,13.46');
		expect(toQuery({ ...map, view: 'hierarchy' }, index).has('map')).toBe(false);
	});

	it('carry the zone the view picks, and read back only a zone', () => {
		const chicago = { ...OPENING, zone: 'America/Chicago' };
		expect(readable(toQuery(chicago, index))).toBe('zone=America/Chicago');
		expect(fromQuery(new URLSearchParams('zone=America/Chicago'), index)).toEqual({
			zone: 'America/Chicago'
		});
		expect(fromQuery(new URLSearchParams('zone=Mars/Olympus'), index)).toEqual({});
		expect(fromQuery(new URLSearchParams('zone='), index)).toEqual({});
		// Any spelling of a zone reads as its standard name.
		expect(fromQuery(new URLSearchParams('zone=america/chicago'), index)).toEqual({
			zone: 'America/Chicago'
		});
	});

	it('read a replayed moment only with its offset from UTC', () => {
		const at = (text: string) => fromQuery(new URLSearchParams({ live: '1', at: text }), index).at;
		expect(at('2026-10-27T14:05:00Z')).toBe('2026-10-27T14:05:00Z');
		expect(at('2026-10-27T14:05:00.000Z')).toBe('2026-10-27T14:05:00.000Z');
		expect(at('2026-10-27T14:05:00-05:00')).toBe('2026-10-27T14:05:00-05:00');
		// Without one it would be read in the zone of whoever opens the link.
		expect(at('2026-10-27T14:05')).toBeUndefined();
		expect(at('2026-10-27')).toBeUndefined();
		expect(at('soon')).toBeUndefined();
	});

	it('skip what no longer matches the network, and keep the rest', () => {
		const q = new URLSearchParams(
			'view=sideways&select=device:gone-01&fail=site:ZZZ&fail=device:c-wan-01&hops=9&dwell=1&wall=1&map=0,95,3&from=a-wan-01&to=gone'
		);
		expect(fromQuery(q, index)).toEqual({
			selection: null,
			whatIf: [{ kind: 'device', id: 'c-wan-01' }],
			topo: { scope: 'network', hops: 2, layout: 'force', grouped: true, center: null },
			wall: { dwell: DEFAULT_DWELL_S }
		});
	});
});

describe('writeItem and readItem', () => {
	it('keep only the links that exist', () => {
		const index = fixtureIndex();
		expect(writeItem({ kind: 'site', id: 'A' })).toBe('site:A');
		expect(readItem(`links:${CIRCUIT} nope`, index)).toEqual({ kind: 'links', ids: [CIRCUIT] });
		expect(readItem('links:nope', index)).toBeNull();
		expect(readItem('router:a-wan-01', index)).toBeNull();
	});

	it('read back links into a transport whose name has a space', () => {
		const topology = structuredClone(layeredFixture);
		const mpls = 'b-wan-01:GigabitEthernet0/0/0--transport:Mesa MPLS';
		topology.transports.push({
			name: 'Mesa MPLS',
			kind: 'private-wan',
			network: 'black',
			tags: []
		});
		topology.links.push({
			a: { device: 'b-wan-01', interface: 'GigabitEthernet0/0/0' },
			b: { transport: 'Mesa MPLS' },
			speed_mbps: 100,
			kind: 'wan',
			circuit: {
				carrier: 'Mesa Carrier',
				carrier_circuit_id: 'ME-1',
				carriers: [],
				type: 'carrier'
			},
			carries: [],
			edges: [],
			neighbors: [],
			id: mpls
		});
		const index = indexTopology(topology);
		const both = { kind: 'links' as const, ids: [mpls, CIRCUIT] };
		expect(readItem(writeItem(both), index)).toEqual(both);
		expect(readItem(`links:${CIRCUIT} ${mpls}`, index)).toEqual({
			kind: 'links',
			ids: [CIRCUIT, mpls]
		});
	});
});

describe('readable', () => {
	it('leaves colons, commas, and slashes unescaped, and still reads back', () => {
		const index = fixtureIndex();
		const q = toQuery({ ...OPENING, selection: { kind: 'links', ids: [CIRCUIT] } }, index);
		const text = readable(q);
		expect(text).toBe('select=links:a-wan-01:Gi1/0/1--c-wan-01:Gi1/0/1');
		expect(fromQuery(new URLSearchParams(text), index).selection).toEqual({
			kind: 'links',
			ids: [CIRCUIT]
		});
	});
});

describe('movesOn', () => {
	const device = (id: string) => ({ kind: 'device' as const, id });

	it('goes somewhere new for another view, selection, path, problem, or "what if"', () => {
		expect(movesOn(OPENING, { ...OPENING, view: 'hierarchy' })).toBe(true);
		expect(movesOn(OPENING, { ...OPENING, selection: device('a') })).toBe(true);
		const selected = { ...OPENING, selection: device('a') };
		expect(movesOn(selected, { ...selected, selection: device('b') })).toBe(true);
		expect(movesOn(selected, { ...selected, path: { from: 'a', to: 'b' } })).toBe(true);
		expect(movesOn(selected, { ...selected, problem: 'p1' })).toBe(true);
		expect(movesOn(selected, { ...selected, whatIf: [device('a')] })).toBe(true);
	});

	it('goes somewhere new for another neighborhood, but only in the topology view', () => {
		const topology: Shared = { ...OPENING, view: 'topology' };
		const around = (id: string): Shared => ({
			...topology,
			topo: { ...topology.topo, scope: 'neighborhood', center: device(id) }
		});
		expect(movesOn(topology, around('a'))).toBe(true);
		expect(movesOn(around('a'), around('b'))).toBe(true);
		expect(movesOn(around('a'), { ...around('a'), topo: { ...around('a').topo, hops: 3 } })).toBe(
			false
		);
		expect(movesOn(OPENING, { ...OPENING, topo: around('a').topo })).toBe(false);
	});

	it('goes somewhere new when discovery goes on the map, and stays when it comes off', () => {
		const on = { ...OPENING, discovery: true };
		expect(movesOn(OPENING, on)).toBe(true);
		expect(movesOn(on, OPENING)).toBe(false);
		const index = fixtureIndex();
		expect(toQuery(on, index).toString()).toBe('discovery=1');
		expect(fromQuery(new URLSearchParams('discovery=1'), index)).toEqual({ discovery: true });
	});

	it('opens the shift handover from a link, going somewhere new, and closes it in place', () => {
		const on = { ...OPENING, handover: 8 };
		expect(movesOn(OPENING, on)).toBe(true);
		expect(movesOn(on, { ...on, handover: 12 })).toBe(true);
		expect(movesOn(on, OPENING)).toBe(false);
		const index = fixtureIndex();
		expect(toQuery(on, index).toString()).toBe('handover=8');
		expect(fromQuery(new URLSearchParams('handover=8'), index)).toEqual({ handover: 8 });
		expect(fromQuery(new URLSearchParams('handover=99'), index)).toEqual({ handover: 12 });
	});

	it('opens a saved handover from a link, by its id', () => {
		const index = fixtureIndex();
		const saved = { ...OPENING, handover: '20261027T1200Z' };
		expect(movesOn({ ...OPENING, handover: 12 }, saved)).toBe(true);
		expect(toQuery(saved, index).toString()).toBe('handover=20261027T1200Z');
		expect(fromQuery(new URLSearchParams('handover=20261027T1200Z'), index)).toEqual({
			handover: '20261027T1200Z'
		});
		expect(fromQuery(new URLSearchParams('handover=yesterday'), index)).toEqual({
			handover: 12
		});
	});

	it('opens an incident from a link, by its number, going somewhere new', () => {
		const index = fixtureIndex();
		const on = { ...OPENING, incident: 12 };
		expect(movesOn(OPENING, on)).toBe(true);
		expect(movesOn(on, { ...on, incident: 3 })).toBe(true);
		expect(movesOn(on, OPENING)).toBe(false);
		expect(toQuery(on, index).toString()).toBe('incident=12');
		expect(fromQuery(new URLSearchParams('incident=12'), index)).toEqual({ incident: 12 });
		expect(fromQuery(new URLSearchParams('incident=twelve'), index)).toEqual({});
	});

	it('stays in place when the same place changes how it looks, or is cleared', () => {
		const selected = { ...OPENING, selection: device('a'), live: true };
		expect(movesOn(selected, { ...selected, live: false })).toBe(false);
		expect(movesOn(selected, { ...selected, at: '2026-10-27T14:05:00Z' })).toBe(false);
		expect(movesOn(selected, { ...selected, zone: 'America/Chicago' })).toBe(false);
		expect(movesOn(selected, { ...selected, camera: { lon: 1, lat: 2, zoom: 3 } })).toBe(false);
		expect(movesOn(selected, { ...selected, expanded: ['A'] })).toBe(false);
		expect(movesOn(selected, { ...selected, selection: null })).toBe(false);
	});
});

describe('named networks and layers in links', () => {
	const layered = layeredIndex();

	it('carries the networks shown and a layer selection', () => {
		const q = toQuery(
			{ ...OPENING, networks: ['grey', 'blue'], selection: { kind: 'transport', id: 'INET' } },
			layered
		);
		expect(readable(q)).toBe('select=transport:INET&network=grey,blue');
		expect(fromQuery(q, layered)).toMatchObject({
			networks: ['grey', 'blue'],
			selection: { kind: 'transport', id: 'INET' }
		});
	});

	it('skips networks and names the topology does not have', () => {
		const q = new URLSearchParams('network=gray,grey,grey&select=tunnel:NOPE');
		expect(fromQuery(q, layered)).toMatchObject({ networks: ['grey'], selection: null });
	});

	it('reads every kind of layer by name, and devices, sites, and links as before', () => {
		for (const text of [
			'network:red',
			'tunnel:GREY-A-C',
			'fabric:DMVPN',
			'tenant:T1',
			'external:Nimbus Cloud'
		]) {
			expect(writeItem(readAnyItem(text, layered)!)).toBe(text);
		}
		expect(readAnyItem('device:c-wan-01', layered)).toEqual({ kind: 'device', id: 'c-wan-01' });
		// What-if failures and neighborhood centers stay physical.
		expect(readItem('network:red', layered)).toBeNull();
	});

	it("carries a carrier's circuits failing, while the network has some of its", () => {
		const q = new URLSearchParams('fail=carrier:Northwind Fiber&fail=carrier:Nobody&fail=site:C');
		const found = fromQuery(q, layered);
		expect(found.whatIf).toEqual([
			{ kind: 'carrier', id: 'Northwind Fiber' },
			{ kind: 'site', id: 'C' }
		]);
		expect(toQuery({ ...OPENING, whatIf: found.whatIf ?? [] }, layered).getAll('fail')).toEqual([
			'carrier:Northwind Fiber',
			'site:C'
		]);
	});

	it('carries a carrier failing that is only among the other carriers of a circuit', () => {
		const topology = structuredClone(layeredFixture);
		const [link] = topology.links.filter((l) => l.circuit);
		link!.circuit!.carriers = [{ carrier: 'Pecos Bell', role: 'local_exchange', side: 'a' }];
		const q = new URLSearchParams('fail=carrier:Pecos Bell');
		expect(fromQuery(q, indexTopology(topology)).whatIf).toEqual([
			{ kind: 'carrier', id: 'Pecos Bell' }
		]);
		expect(fromQuery(q, layered).whatIf).toBeUndefined();
	});
});
