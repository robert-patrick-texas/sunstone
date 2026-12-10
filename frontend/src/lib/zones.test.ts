import { afterEach, describe, expect, it } from 'vitest';
import { fixture } from './test-fixture.ts';
import { DEFAULT_TIME_ZONE, zones } from './time.svelte.ts';
import { indexTopology } from './topology.ts';
import { fromQuery } from './url.ts';
import { onMaster, siteZone, viewZone, zoneChoices } from './zones.ts';

const ZONE: Record<string, string> = { A: 'America/Chicago', C: 'America/Denver' };

// Hub A in Chicago, branch C in Denver, hub B with no zone of its own.
const index = indexTopology({
	...fixture,
	sites: fixture.sites.map((s) => (ZONE[s.code] ? { ...s, time_zone: ZONE[s.code] } : s))
});

describe('siteZone', () => {
	it("finds a site's zone, and a device's from its site", () => {
		expect(siteZone(index, { kind: 'site', id: 'A' })).toEqual({
			site: 'A',
			zone: 'America/Chicago'
		});
		expect(siteZone(index, { kind: 'device', id: 'c-acc-01' })).toEqual({
			site: 'C',
			zone: 'America/Denver'
		});
	});

	it('finds none for a site without a zone, links, or nothing selected', () => {
		expect(siteZone(index, { kind: 'site', id: 'B' })).toBeNull();
		expect(siteZone(index, { kind: 'device', id: 'b-wan-01' })).toBeNull();
		expect(siteZone(index, { kind: 'links', ids: [...index.links.keys()].slice(0, 1) })).toBeNull();
		expect(siteZone(index, null)).toBeNull();
	});
});

describe('zoneChoices', () => {
	it('offers the master zone first, then each zone the sites use, by name', () => {
		expect(zoneChoices(index, 'America/New_York', null)).toEqual([
			{ zone: 'America/New_York', master: true, site: null },
			{ zone: 'America/Chicago', master: false, site: null },
			{ zone: 'America/Denver', master: false, site: null }
		]);
	});

	it("puts the selected site's zone second, named for the site", () => {
		expect(zoneChoices(index, 'America/New_York', { kind: 'device', id: 'c-wan-01' })).toEqual([
			{ zone: 'America/New_York', master: true, site: null },
			{ zone: 'America/Denver', master: false, site: 'C' },
			{ zone: 'America/Chicago', master: false, site: null }
		]);
	});

	it('offers each zone once, the master zone as the master', () => {
		expect(zoneChoices(index, 'America/Chicago', { kind: 'site', id: 'A' })).toEqual([
			{ zone: 'America/Chicago', master: true, site: null },
			{ zone: 'America/Denver', master: false, site: null }
		]);
	});

	it('offers a zone once however the sites write it, by its standard name', () => {
		const spelled: Record<string, string> = {
			A: 'america/chicago',
			B: 'US/Central',
			C: 'America/Chicago'
		};
		const odd = indexTopology({
			...fixture,
			sites: fixture.sites.map((s) => ({ ...s, time_zone: spelled[s.code] ?? null }))
		});
		expect(zoneChoices(odd, 'America/New_York', { kind: 'site', id: 'A' })).toEqual([
			{ zone: 'America/New_York', master: true, site: null },
			{ zone: 'America/Chicago', master: false, site: 'A' }
		]);
		expect(zoneChoices(odd, 'America/Chicago', null)).toEqual([
			{ zone: 'America/Chicago', master: true, site: null }
		]);
		expect(siteZone(odd, { kind: 'site', id: 'B' })).toEqual({
			site: 'B',
			zone: 'America/Chicago'
		});
	});

	it('leaves out a zone the browser does not know', () => {
		const odd = indexTopology({
			...fixture,
			sites: fixture.sites.map((s) => ({ ...s, time_zone: 'Mars/Olympus' }))
		});
		expect(zoneChoices(odd, 'America/New_York', { kind: 'site', id: 'A' })).toEqual([
			{ zone: 'America/New_York', master: true, site: null }
		]);
	});
});

describe('onMaster and viewZone', () => {
	afterEach(() => {
		zones.master = DEFAULT_TIME_ZONE;
		zones.view = null;
	});

	it("reads a link's zone, however written, as none when it is the master zone", () => {
		const linked = (query: string) =>
			viewZone(fromQuery(new URLSearchParams(query), index).zone ?? null);
		expect(linked('zone=America/New_York')).toBeNull();
		expect(linked('zone=america/new_york')).toBeNull();
		expect(linked('zone=america/chicago')).toBe('America/Chicago');
		zones.master = 'America/Chicago';
		expect(linked('zone=US/Central')).toBeNull();
		expect(linked('zone=America/New_York')).toBe('America/New_York');
	});

	it('is true until the view picks a zone other than the master zone', () => {
		expect(onMaster()).toBe(true);
		zones.view = 'America/Chicago';
		expect(onMaster()).toBe(false);
		zones.master = 'America/Chicago';
		expect(onMaster()).toBe(true);
	});
});
