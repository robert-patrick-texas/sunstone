import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Site } from './api/topology.ts';
import type { Geocoded } from './api/geocoding.ts';
import { onReload } from './overrides.svelte.ts';
import {
	addressOf,
	asked,
	noteFor,
	positionText,
	sourceText,
	usePosition
} from './SitePosition.svelte';
import { site } from './test-fixture.ts';

const approximate = (
	source: 'postal_code' | 'city' | 'state',
	detail: string,
	more: Partial<Site> = {}
): Site => ({
	code: 'AUS',
	name: 'Austin',
	position: { latitude: 30.2672, longitude: -97.7431, source, detail },
	...more
});

const NOMINATIM: Geocoded = {
	service: 'nominatim',
	matches: [{ latitude: 30.26715, longitude: -97.74306, address: 'Austin, Travis County, Texas' }],
	credit: '© OpenStreetMap contributors'
};

describe('the position line', () => {
	it("gives a site's own coordinates, with no source", () => {
		const own = site('DAL', 'Dallas', 32.77671, -96.79701);
		expect(positionText(own)).toBe('32.7767, -96.7970');
		expect(sourceText(own)).toBeNull();
	});

	it('says where an approximate position comes from', () => {
		expect(positionText(approximate('city', 'Austin, TX'))).toBe('30.2672, -97.7431');
		expect(sourceText(approximate('postal_code', '75201'))).toBe('Approximate: from ZIP 75201');
		expect(sourceText(approximate('city', 'Austin, TX'))).toBe('Approximate: from Austin, TX');
		expect(sourceText(approximate('state', 'TX'))).toBe('Approximate: from TX');
	});

	it('says a site with no position needs a location', () => {
		const none: Site = { code: 'X', name: 'X', position: null };
		expect(positionText(none)).toBe('Needs location');
		expect(sourceText(none)).toBeNull();
	});
});

describe('the address asked', () => {
	it("starts from the site's address, empty where it has none", () => {
		const s = approximate('postal_code', '78701', {
			address1: '100 Congress Ave',
			postal_code: '78701'
		});
		expect(addressOf(s)).toEqual({
			address1: '100 Congress Ave',
			address2: '',
			city: '',
			state: '',
			postal_code: '78701',
			country: ''
		});
	});

	it('trims each field, and sends a blank one as none', () => {
		const form = {
			...addressOf(approximate('state', 'TX')),
			city: ' Austin ',
			state: 'TX',
			country: ' '
		};
		expect(asked(form)).toEqual({
			address1: null,
			address2: null,
			city: 'Austin',
			state: 'TX',
			postal_code: null,
			country: null
		});
	});
});

describe('using a match', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
		onReload(async () => {});
	});

	it('names the service in the note, with the credit it asks for', () => {
		const [match] = NOMINATIM.matches;
		expect(noteFor(NOMINATIM, match!)).toBe(
			'Found by Nominatim: Austin, Travis County, Texas · © OpenStreetMap contributors'
		);
		const census: Geocoded = { ...NOMINATIM, service: 'census', credit: null };
		expect(noteFor(census, match!)).toBe(
			'Found by the US Census Bureau: Austin, Travis County, Texas'
		);
	});

	it("locks the site's latitude and longitude in one request, then fetches the overrides again", async () => {
		const sent: unknown[] = [];
		const fetch = vi.fn(async (_url: string, init: RequestInit) => {
			sent.push(JSON.parse(String(init.body)));
			return new Response(JSON.stringify({}), { status: 200 });
		});
		vi.stubGlobal('fetch', fetch);
		const reload = vi.fn(async () => {});
		onReload(reload);
		const [match] = NOMINATIM.matches;
		await usePosition('AUS', NOMINATIM, match!, 'Pat');
		expect(fetch.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
			['api/overrides', 'POST']
		]);
		const note = noteFor(NOMINATIM, match!);
		const lock = { target: { kind: 'site', id: 'AUS', interface: null }, kind: 'lock', note };
		expect(sent).toEqual([
			[
				{ ...lock, key: 'latitude', value: '30.26715', by: 'Pat', expires: null },
				{ ...lock, key: 'longitude', value: '-97.74306', by: 'Pat', expires: null }
			]
		]);
		expect(reload).toHaveBeenCalledOnce();
	});

	it('makes neither lock when the API refuses them, and says why', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(
				async () => new Response(JSON.stringify({ detail: 'No site AUS now' }), { status: 400 })
			)
		);
		const reload = vi.fn(async () => {});
		onReload(reload);
		await expect(usePosition('AUS', NOMINATIM, NOMINATIM.matches[0]!, 'Pat')).rejects.toThrow(
			'No site AUS now'
		);
		expect(reload).not.toHaveBeenCalled();
	});
});
