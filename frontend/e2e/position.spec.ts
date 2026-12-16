/**
 * Finding a site's position online, on the layered sample, where the Annex
 * site has no location at all. The geocoding service is faked with
 * page.route, so no request leaves the machine; the locks Use makes go to
 * the server, and each test withdraws them, so later tests see the sample
 * as it was.
 */
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

const details = (page: Page) => page.getByRole('complementary', { name: 'Details' });
const heading = (page: Page) => details(page).getByRole('heading', { level: 2 });

async function searchFor(page: Page, text: string): Promise<void> {
	await page.getByRole('combobox', { name: 'Search' }).fill(text);
	await page.keyboard.press('Enter');
}

/** Say which services find positions online; with `found`, answer each search with it. */
async function geocoding(
	page: Page,
	services: { census: boolean; nominatim: boolean },
	found?: unknown
): Promise<unknown[]> {
	const asked: unknown[] = [];
	await page.route('**/api/geocoding', async (route) => {
		if (route.request().method() === 'GET') return route.fulfill({ json: services });
		asked.push(route.request().postDataJSON());
		return found
			? route.fulfill({ json: found })
			: route.fulfill({
					status: 409,
					json: { detail: 'No service finds positions for this address' }
				});
	});
	return asked;
}

interface Listed {
	id: string;
	target: { kind: string; id: string };
	key: string | null;
	value: string | null;
	note: string;
	by: string;
	state: string;
}

/** The overrides on the Annex site that apply now. */
async function onAnnex(request: APIRequestContext): Promise<Listed[]> {
	const listed = (await (await request.get('/api/overrides')).json()) as { overrides: Listed[] };
	return listed.overrides.filter(
		(o) => o.target.kind === 'site' && o.target.id === 'ANX' && o.state === 'active'
	);
}

test.beforeEach(async ({ page }) => {
	await page.goto('/');
	await expect(page.getByText(/^23 sites · 117 devices/)).toBeVisible();
});

test.afterEach(async ({ page, request }) => {
	await page.unrouteAll({ behavior: 'ignoreErrors' });
	for (const o of await onAnnex(request)) {
		await request.post(`/api/overrides/${o.id}/withdraw`, { data: { by: 'e2e' } });
	}
});

test('with no service on, a site that needs a location offers no search', async ({ page }) => {
	await geocoding(page, { census: false, nominatim: false });
	await expect(page.getByText('1 needs location')).toBeVisible();
	await searchFor(page, 'Annex');
	await expect(heading(page)).toHaveText('ANX · Annex');
	await expect(details(page).getByText('South · Needs location', { exact: true })).toBeVisible();
	await expect(details(page).getByRole('button', { name: /^Find position/ })).toHaveCount(0);
});

test('a position found online locks both coordinates of a site that had none', async ({
	page,
	request
}) => {
	const found = {
		service: 'nominatim',
		matches: [
			{ latitude: 31.54933, longitude: -97.14667, address: 'Waco, McLennan County, Texas' },
			{ latitude: 31.5601, longitude: -97.1867, address: 'Waco Lake, Texas' }
		],
		credit: '© OpenStreetMap contributors'
	};
	const asked = await geocoding(page, { census: false, nominatim: true }, found);
	const posted: unknown[] = [];
	page.on('request', (r) => {
		if (r.method() === 'POST' && r.url().endsWith('/api/overrides')) posted.push(r.postDataJSON());
	});
	await expect(page.getByText('1 needs location')).toBeVisible();

	await searchFor(page, 'Annex');
	await expect(heading(page)).toHaveText('ANX · Annex');
	await details(page)
		.getByRole('button', { name: /^Find position/ })
		.click();
	const form = details(page).getByRole('form', { name: 'Find position of ANX' });
	// The site has no address: the operator gives one.
	await expect(form.getByLabel('City')).toHaveValue('');
	await form.getByLabel('City').fill('Waco');
	await form.getByLabel('State').fill('TX');
	await form.getByRole('button', { name: 'Find', exact: true }).click();

	const matches = form.getByRole('list', { name: 'Matches' });
	await expect(matches.getByRole('listitem')).toHaveCount(2);
	await expect(form.getByText('© OpenStreetMap contributors')).toBeVisible();
	expect(asked).toEqual([
		{
			address1: null,
			address2: null,
			city: 'Waco',
			state: 'TX',
			postal_code: null,
			country: null
		}
	]);

	await form.getByLabel('Your name').fill('Pat');
	await matches.getByRole('button', { name: 'Use Waco, McLennan County, Texas' }).click();
	await expect(form).toHaveCount(0);
	// The site is placed now, by the coordinates locked here.
	await expect(details(page).getByText('South · 31.5493, -97.1467')).toBeVisible();
	await expect(details(page).getByText('· Latitude locked here')).toBeVisible();
	await expect(details(page).getByText('· Longitude locked here')).toBeVisible();
	await expect(page.getByText('1 needs location')).toHaveCount(0);

	// Both locks went in one request, and the server keeps both.
	expect(posted).toHaveLength(1);
	const note = 'Found by Nominatim: Waco, McLennan County, Texas · © OpenStreetMap contributors';
	const locks = (await onAnnex(request)).sort((a, b) => String(a.key).localeCompare(String(b.key)));
	expect(locks).toMatchObject([
		{ key: 'latitude', value: '31.54933', note, by: 'Pat' },
		{ key: 'longitude', value: '-97.14667', note, by: 'Pat' }
	]);
});
