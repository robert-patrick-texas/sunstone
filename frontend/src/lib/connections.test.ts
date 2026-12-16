import { describe, expect, it } from 'vitest';
import type { Link, Topology } from './api/topology.ts';
import {
	carriersOf,
	carrierText,
	circuitsOf,
	edgeBoundary,
	fabricRoles,
	idsOf,
	idWords,
	joins,
	linkRoles,
	pathText,
	ratesText,
	rolesText,
	showsOf,
	tunnelRoles
} from './connections.ts';
import { groupLabels, search, topologyEntries } from './search.ts';
import { layeredFixture } from './test-fixture.ts';
import { cidOf, indexTopology, linkName } from './topology.ts';

const topology: Topology = structuredClone(layeredFixture);
const byId = (id: string): Link => {
	const found = topology.links.find((l) => l.id === id);
	if (!found) throw new Error(id);
	return found;
};
const INET = 'c-wan-01:GigabitEthernet0/0/0--transport:INET';
const WAN = 'a-wan-01:Gi1/0/1--c-wan-01:Gi1/0/1';
const CABLE = 'c-acc-01:Te1/0/49--c-wan-01:Te1/0/1';
const TENANT = 'c-acc-02:Gi1/0/9--external:r1-c:black';

describe('linkRoles', () => {
	it('implies roles only where the far end leaves no doubt', () => {
		expect(linkRoles(topology, byId(WAN))).toEqual({ edges: ['transit'], source: 'implied' });
		expect(linkRoles(topology, byId(CABLE))).toEqual({ edges: [], source: 'implied' });
		expect(linkRoles(topology, byId(TENANT))).toEqual({ edges: ['access'], source: 'implied' });
		// Routing policy at the site decides what a circuit into a transport is for.
		expect(linkRoles(topology, byId(INET))).toEqual({ edges: [], source: 'tbd' });
		const said = { ...byId(INET), edges: ['transit', 'egress'] as Link['edges'] };
		expect(linkRoles(topology, said)).toEqual({ edges: ['transit', 'egress'], source: 'declared' });
	});

	it('says them in a few words', () => {
		expect(rolesText(linkRoles(topology, byId(INET)))).toBe('TBD');
		expect(rolesText(linkRoles(topology, byId(CABLE)))).toBe('Internal');
		expect(rolesText(linkRoles(topology, byId(WAN)))).toBe('Transit (implied)');
		expect(edgeBoundary('egress')).toMatch(/outward/);
	});

	it('makes tunnels between our devices and fabrics transit', () => {
		const [tunnel] = topology.tunnels;
		const [fabric] = topology.fabrics;
		if (!tunnel || !fabric) throw new Error('fixture');
		expect(tunnelRoles(topology, tunnel).edges).toEqual(['transit']);
		expect(fabricRoles(fabric)).toEqual({ edges: ['transit'], source: 'implied' });
	});
});

describe('ids', () => {
	it('names a circuit by the enterprise CID, else a cable ID, else the carrier’s', () => {
		const inet = byId(INET);
		expect(linkName(inet)).toBe('Circuit NO-2');
		const cabled = { ...inet, cable_id: 'C-C0001' };
		expect(cidOf(cabled)).toBe('C-C0001');
		const ours = { ...cabled, circuit: { ...inet.circuit!, enterprise_circuit_id: 'C-INET-01' } };
		expect(cidOf(ours)).toBe('C-INET-01');
		expect(linkName(ours)).toBe('Circuit C-INET-01');
		expect(cidOf(byId(CABLE))).toBeNull();
		const xc = {
			...byId(WAN),
			circuit: {
				carrier: 'Granite Colo',
				carrier_circuit_id: 'XC-1',
				carriers: [],
				type: 'cross-connect' as const
			}
		};
		expect(linkName(xc)).toBe('Cross-connect XC-1');
		expect(pathText(xc)).toBe('Cross-connect · Granite Colo');
		expect(pathText(byId(CABLE))).toBe('Our own cable');
	});

	it('lists the IDs a connection goes by, each with its label', () => {
		const inet = byId(INET);
		const circuit = { ...inet.circuit!, enterprise_circuit_id: 'C-INET-01' };
		expect(idsOf({ ...inet, circuit })).toEqual([
			{ label: 'CID', value: 'C-INET-01', field: null },
			{ label: 'Carrier CID', value: 'NO-2', field: null }
		]);
		expect(idsOf({ ...byId(CABLE), cable_id: 'C-C0007' })).toEqual([
			{ label: 'Cable ID', value: 'C-C0007', field: 'cable_id' }
		]);
		const [tunnel] = topology.tunnels;
		expect(idsOf({ ...tunnel!, enterprise_id: 'TUN-1', circuit })).toEqual([
			{ label: 'CID', value: 'TUN-1', field: 'enterprise_id' },
			{ label: 'Circuit CID', value: 'C-INET-01', field: null },
			{ label: 'Carrier CID', value: 'NO-2', field: null }
		]);
		expect(idsOf(byId(CABLE))).toEqual([]);
	});

	it('says who else carries a circuit, and the rates it is held to', () => {
		expect(
			carrierText({
				carrier: 'Pecos Bell',
				role: 'local_exchange',
				side: 'a',
				carrier_circuit_id: '12/KXFU/204411'
			})
		).toBe('Pecos Bell · local exchange · A side · 12/KXFU/204411');
		expect(carrierText({ carrier: 'Granite Colo', role: 'cross_connect' })).toBe(
			'Granite Colo · cross-connect'
		);
		expect(carrierText({ carrier: 'Gulf Coast Bell' })).toBe('Gulf Coast Bell');
		const circuit = byId(INET).circuit!;
		expect(ratesText(circuit)).toBeNull();
		expect(ratesText(null)).toBeNull();
		expect(ratesText({ ...circuit, port_mbps: 1000, down_mbps: 500, up_mbps: 100 })).toBe(
			'500M toward A, 100M toward Z · port 1G'
		);
		expect(ratesText({ ...circuit, down_mbps: 300, up_mbps: 300 })).toBe('300M each way');
		expect(ratesText({ ...circuit, up_mbps: 0.5 })).toBe('0.5M toward Z');
	});

	it('finds every value in a free-form carrier CID', () => {
		expect(idWords('ME-1 / Pecos Bell 12/KXFU/204411')).toEqual([
			'ME-1 / Pecos Bell 12/KXFU/204411',
			'ME-1',
			'Pecos Bell 12/KXFU/204411'
		]);
		expect(idWords(null)).toEqual([]);
	});

	it('finds every carrier on a circuit, and every circuit a carrier is on', () => {
		const inet = byId(INET);
		const local = { carrier: 'Pecos Bell', role: 'local_exchange' as const, side: 'a' as const };
		const circuit = { ...inet.circuit!, carriers: [local, { ...local, side: 'z' as const }] };
		expect(carriersOf(circuit)).toEqual(['Northwind Fiber', 'Pecos Bell']);
		expect(carriersOf(byId(CABLE).circuit)).toEqual([]);
		expect(circuitsOf(topology, 'Northwind Fiber')).toHaveLength(2);
		const changed = {
			...topology,
			links: topology.links.map((l) => (l.id === INET ? { ...l, circuit } : l))
		};
		expect(circuitsOf(changed, 'Pecos Bell')).toEqual([INET]);
		expect(circuitsOf(changed, 'Nobody')).toEqual([]);
	});

	it('joins a transport only through circuits for transit, or TBD', () => {
		expect(joins(byId(INET))).toBe(true);
		expect(joins({ ...byId(INET), edges: ['transit', 'egress'] })).toBe(true);
		expect(joins({ ...byId(INET), edges: ['peering'] })).toBe(false);
		expect(joins({ ...byId(TENANT), edges: ['access'] })).toBe(true);
	});

	it('takes what a port shows to be the far end only between our devices', () => {
		expect(showsOf(byId(WAN))).toEqual(['far-end']);
		expect(showsOf(byId(INET))).toEqual([]);
		expect(showsOf({ ...byId(INET), neighbors: ['provider'] })).toEqual(['provider']);
	});
});

describe('search by what carries a connection', () => {
	const changed = structuredClone(layeredFixture);
	changed.links = changed.links.map((l) =>
		l.id === INET
			? {
					...l,
					edges: ['transit', 'egress'],
					circuit: {
						carrier: 'Northwind Fiber',
						carrier_circuit_id: 'NO-2 / Pecos Bell 12/KXFU/204411',
						enterprise_circuit_id: 'C-INET-01',
						carriers: [
							{ carrier: 'Gulf Coast Bell', side: 'z', carrier_circuit_id: '31/KQGS/558120' }
						],
						type: 'carrier'
					}
				}
			: l.id === CABLE
				? { ...l, cable_id: 'C-C0007', medium: 'fiber' }
				: l
	);
	const index = indexTopology(changed);
	const look = (query: string) =>
		search(query, [topologyEntries(index)], groupLabels(index))[0]?.entries.map((e) => e.label);

	it('finds a circuit by every ID, part of the carrier’s, and other carriers’', () => {
		expect(look('C-INET-01')).toEqual(['Circuit C-INET-01']);
		expect(look('NO-2')).toEqual(['Circuit C-INET-01']);
		expect(look('KXFU/204411')).toEqual(['Circuit C-INET-01']);
		expect(look('31/KQGS/558120')).toEqual(['Circuit C-INET-01']);
		expect(look('gulf coast')).toEqual(['Circuit C-INET-01']);
		expect(look('C-C0007')).toEqual(['c-wan-01 Te1/0/1 – c-acc-01 Te1/0/49']);
	});

	it('finds connections by role, TBD included', () => {
		expect(look('egress')).toEqual(['Circuit C-INET-01']);
		expect(look('tbd')).toEqual(['Circuit NO-1']);
	});
});
