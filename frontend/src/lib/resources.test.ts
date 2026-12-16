import { describe, expect, it } from 'vitest';
import type { Topology } from './api/topology.ts';
import type { StatusReport } from './api/status.ts';
import {
	linkByCid,
	membersOf,
	resourceDevices,
	resourceSites,
	resourcesHolding,
	resourcesNeeding
} from './resources.ts';
import { layeredFixture } from './test-fixture.ts';
import { indexTopology } from './topology.ts';

function index() {
	const t: Topology = structuredClone(layeredFixture);
	t.links = t.links.map((l) =>
		l.circuit?.carrier_circuit_id === 'NO-1'
			? { ...l, circuit: { ...l.circuit, enterprise_circuit_id: 'A-INET-01' } }
			: l.circuit?.carrier_circuit_id === 'NO-2'
				? { ...l, circuit: { ...l.circuit, enterprise_circuit_id: 'C-INET-01' } }
				: l.id === 'c-acc-01:Te1/0/49--c-wan-01:Te1/0/1'
					? { ...l, cable_id: 'C-C0007' }
					: l
	);
	t.resources = [
		{
			name: 'Access',
			tags: [],
			circuits: ['A-INET-01', 'C-INET-01'],
			tunnels: [],
			fabrics: [],
			resources: []
		},
		{
			name: 'Cloud',
			tags: [],
			circuits: [],
			tunnels: ['GREY-A-C'],
			fabrics: ['DMVPN'],
			resources: ['Access']
		}
	];
	return indexTopology(t);
}

describe('resources', () => {
	it("finds circuits by the enterprise's CID alone", () => {
		const i = index();
		expect(linkByCid(i, 'A-INET-01')?.circuit?.carrier_circuit_id).toBe('NO-1');
		expect(linkByCid(i, 'C-INET-01')?.circuit?.carrier_circuit_id).toBe('NO-2');
		// Not by the carrier's CID, nor by a cable's ID.
		expect(linkByCid(i, 'NO-1')).toBeUndefined();
		expect(linkByCid(i, 'C-C0007')).toBeUndefined();
	});

	it('lists members circuits first, then tunnels, fabrics, and resources', () => {
		const i = index();
		const kinds = membersOf(i, i.resources.get('Cloud')!).map((m) => `${m.kind}:${m.name}`);
		expect(kinds).toEqual(['tunnel:GREY-A-C', 'fabric:DMVPN', 'resource:Access']);
	});

	it('gathers the devices and sites of its members, inner resources included', () => {
		const i = index();
		expect(resourceDevices(i, 'Access').sort()).toEqual(['a-wan-01', 'c-wan-01']);
		expect(resourceDevices(i, 'Cloud').sort()).toEqual([
			'a-acc-01',
			'a-wan-01',
			'b-wan-01',
			'c-acc-02',
			'c-wan-01'
		]);
		expect(resourceSites(i, 'Cloud').sort()).toEqual(['A', 'B', 'C']);
	});

	it('says which resources hold something directly', () => {
		const i = index();
		const link = linkByCid(i, 'A-INET-01')!;
		expect(resourcesHolding(i, { kind: 'links', ids: [link.id] }).map((r) => r.name)).toEqual([
			'Access'
		]);
		expect(resourcesHolding(i, { kind: 'resource', id: 'Access' }).map((r) => r.name)).toEqual([
			'Cloud'
		]);
		expect(resourcesHolding(i, { kind: 'fabric', id: 'DMVPN' }).map((r) => r.name)).toEqual([
			'Cloud'
		]);
	});

	it('lists those needing someone, offline first', () => {
		const r = (name: string, status: 'operational' | 'degraded' | 'offline') => ({
			name,
			status,
			reasons: [],
			members: []
		});
		const report = {
			resources: [r('a', 'degraded'), r('b', 'operational'), r('c', 'offline')]
		} as unknown as StatusReport;
		expect(resourcesNeeding(report).map((x) => x.name)).toEqual(['c', 'a']);
	});
});
