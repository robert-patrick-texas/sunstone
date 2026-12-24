import { describe, expect, it } from 'vitest';
import type { DeviceState, InterfaceState } from './api/state.ts';
import type { Device } from './api/topology.ts';
import { indexState } from './live.ts';
import { circuitsWorstFirst, listDevices, MANY_DEVICES, waysOut } from './SiteDetails.svelte';
import { layeredIndex } from './test-fixture.ts';

const AT = '2026-12-15T16:30:00Z';

function state(device: string, extra: Partial<DeviceState> = {}): DeviceState {
	return { device, status: 'up', observed_at: AT, stale: false, reachability: [], ...extra };
}

function live(devices: DeviceState[], interfaces: InterfaceState[] = []) {
	return indexState({
		source: 'test',
		generated_at: AT,
		positions: [],
		tunnels: [],
		devices,
		interfaces
	});
}

const some = (n: number, role: Device['role'], prefix: string): Device[] =>
	Array.from({ length: n }, (_, i) => ({ name: `${prefix}-${i + 1}`, role })) as Device[];

describe('the devices of a site', () => {
	const lossy = { reachability: [{ position: 'west', rtt_ms: 3, loss_pct: 5 }] };

	it('are listed worst first, then by name', () => {
		const devices = some(5, 'access', 'a');
		const now = live([
			state('a-1'),
			state('a-2', { stale: true }),
			state('a-3', lossy),
			state('a-4', { status: 'down' })
		]);
		const { listed, roles } = listDevices(devices, now);
		expect(listed.map((d) => [d.device.name, d.health])).toEqual([
			['a-4', 'down'],
			['a-3', 'degraded'],
			['a-2', 'nodata'],
			['a-1', 'up'],
			// No one watches it, which is not that it is up.
			['a-5', 'unmonitored']
		]);
		expect(roles).toEqual([]);
	});

	it('at a site with many are those in trouble, then a line for each role', () => {
		const devices = [...some(2, 'wan-edge', 'w'), ...some(MANY_DEVICES, 'access', 'a')];
		const now = live([
			...devices.slice(0, 20).map((d) => state(d.name)),
			state('a-20', { status: 'down' })
		]);
		const { listed, roles } = listDevices(devices, now);
		expect(listed.map((d) => d.device.name)).toEqual(['a-20']);
		expect(roles.map((r) => [r.role, r.devices.length])).toEqual([
			['wan-edge', 2],
			['access', MANY_DEVICES - 1]
		]);
		// Without live state nothing is known to be wrong.
		expect(listDevices(devices, null).listed).toEqual([]);
	});
});

describe('the circuits of a site', () => {
	it('are listed down first, then the fullest', () => {
		const index = layeredIndex();
		const ways = [...index.sites.keys()].flatMap((code) => waysOut(index, code));
		const circuits = ways.filter((w) => w.link.circuit);
		expect(circuits.length).toBeGreaterThan(2);
		const [first, second, third] = circuits.filter(
			(w, i) => circuits.findIndex((x) => x.link.id === w.link.id) === i
		);
		const port = (w: typeof first, extra: Partial<InterfaceState>): InterfaceState => ({
			device: w!.local.device,
			interface: w!.local.interface,
			oper: 'up',
			in_pct: 5,
			out_pct: 5,
			observed_at: AT,
			stale: false,
			...extra
		});
		const now = live(
			[first, second, third].map((w) => state(w!.local.device)),
			[
				port(first, { out_pct: 40 }),
				port(second, { out_pct: 97 }),
				port(third, { oper: 'down', in_pct: null, out_pct: null })
			]
		);
		const order = circuitsWorstFirst([first!, second!, third!], now);
		expect(order.map((w) => w.link.id)).toEqual([third!.link.id, second!.link.id, first!.link.id]);
	});
});
