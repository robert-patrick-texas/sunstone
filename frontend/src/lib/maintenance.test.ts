import { afterEach, describe, expect, it, vi } from 'vitest';
import type { OverrideNow } from './api/overrides.ts';
import type { Window } from './api/operations.ts';
import { phaseOf, span, targetName, windowsFor } from './maintenance.ts';
import { overrides } from './overrides.svelte.ts';
import { planMaintenance, ui } from './state.svelte.ts';
import { fixtureIndex } from './test-fixture.ts';
import { DEFAULT_TIME_ZONE, zones } from './time.svelte.ts';

const CIRCUIT = 'a-wan-01:Gi1/0/1--c-wan-01:Gi1/0/1';

afterEach(() => {
	overrides.list = [];
	zones.master = DEFAULT_TIME_ZONE;
	zones.view = null;
	ui.planning = null;
	vi.useRealTimers();
});

function window(id: string, targets: Window['targets']): Window {
	return {
		id,
		title: id,
		start: '2026-10-27T14:00:00Z',
		end: '2026-10-27T16:00:00Z',
		targets,
		note: '',
		by: 'Pat',
		saved_at: '2026-10-27T13:00:00Z'
	};
}

const WINDOWS = [
	window('site-c', [{ kind: 'site', id: 'C' }]),
	window('router', [{ kind: 'device', id: 'a-wan-01' }]),
	window('circuit', [{ kind: 'links', ids: [CIRCUIT] }])
];

describe('phaseOf', () => {
	it('tells coming, open, and ended windows apart', () => {
		const [w] = WINDOWS;
		expect(w && phaseOf(w, Date.parse('2026-10-27T13:59:00Z'))).toBe('upcoming');
		expect(w && phaseOf(w, Date.parse('2026-10-27T14:00:00Z'))).toBe('open');
		expect(w && phaseOf(w, Date.parse('2026-10-27T16:00:00Z'))).toBe('ended');
	});
});

describe('span', () => {
	it('gives the times in the zone shown', () => {
		const [w] = WINDOWS;
		expect(w && span(w)).toBe('Tue 10:00 – Tue 12:00');
		zones.view = 'America/Chicago';
		expect(w && span(w)).toBe('Tue 09:00 – Tue 11:00');
	});
});

describe('planMaintenance', () => {
	it('starts a draft at the next 5-minute mark, for an hour', () => {
		vi.useFakeTimers();
		vi.setSystemTime(new Date('2026-12-10T19:02:30Z'));
		planMaintenance([{ kind: 'site', id: 'C' }]);
		const start = '2026-12-10T19:05:00.000Z';
		expect(ui.planning).toMatchObject({ start, end: '2026-12-10T20:05:00.000Z' });
	});
});

describe('windowsFor', () => {
	const index = fixtureIndex();
	const ids = (item: Parameters<typeof windowsFor>[2]) =>
		windowsFor(index, WINDOWS, item).map((w) => w.id);

	it('finds a device through its own name or its site', () => {
		expect(ids({ kind: 'device', id: 'c-acc-01' })).toEqual(['site-c']);
		expect(ids({ kind: 'device', id: 'a-wan-01' })).toEqual(['router']);
	});

	it('finds a site through any of its devices', () => {
		expect(ids({ kind: 'site', id: 'A' })).toEqual(['router']);
	});

	it('finds a link through itself or a device at either end', () => {
		expect(ids({ kind: 'links', ids: [CIRCUIT] })).toEqual(['router', 'circuit']);
	});
});

describe('targetName', () => {
	it('names devices, whole sites, and links', () => {
		const index = fixtureIndex();
		expect(targetName(index, { kind: 'device', id: 'c-wan-01' })).toBe('c-wan-01');
		expect(targetName(index, { kind: 'site', id: 'C' })).toBe('C (whole site)');
		expect(targetName(index, { kind: 'links', ids: [CIRCUIT] })).toBe('Circuit ME-1');
	});

	it('names devices by their new names', () => {
		overrides.list = [renamed('c-acc-01', 'C ACC One')];
		const index = fixtureIndex();
		expect(targetName(index, { kind: 'device', id: 'c-acc-01' })).toBe('C ACC One');
		expect(targetName(index, { kind: 'links', ids: ['c-acc-01:Te1/0/49--c-wan-01:Te1/0/1'] })).toBe(
			'c-wan-01 – C ACC One'
		);
	});
});

function renamed(device: string, value: string): OverrideNow {
	return {
		id: 'o1',
		target: { kind: 'device', id: device, interface: null },
		kind: 'rename',
		key: null,
		value,
		note: '',
		by: 'Pat',
		at: '2026-10-27T13:00:00Z',
		expires: null,
		renewed: null,
		withdrawn: null,
		state: 'active',
		reason: null,
		topology_value: null
	};
}
