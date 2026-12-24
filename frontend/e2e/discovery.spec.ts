import { expect, test, type Page } from '@playwright/test';

const details = (page: Page) => page.getByRole('complementary', { name: 'Details' });
const discovery = (page: Page) => page.getByRole('region', { name: 'Discovery' });

async function searchFor(page: Page, text: string): Promise<void> {
	await page.getByRole('combobox', { name: 'Search' }).fill(text);
	await page.keyboard.press('Enter');
}

test.beforeEach(async ({ page }) => {
	await page.goto('/');
	await expect(page.getByText('5 sites · 52 devices · 106 links')).toBeVisible();
});

test('discovery lists where the network and the documentation disagree', async ({ page }) => {
	await page.keyboard.press('d');
	await expect(discovery(page).getByText(/of 106 documented links confirmed/)).toBeVisible();
	await expect(discovery(page).getByText(/devices\s+answered/)).toBeVisible();
	// The simulator seeds a disagreement of each kind; whichever discovery can see now.
	const first = discovery(page).locator('button.finding').first();
	const detail = (await first.locator('.detail').textContent()) ?? '';
	await first.click();
	await expect(first).toHaveAttribute('aria-pressed', 'true');
	// While the list shows, what the details say of it is open.
	await expect(details(page).getByText(/^Discovery( \(\d+\))?$/)).toBeVisible();
	await expect(details(page).getByText(detail)).toBeVisible();
});

test('a device and a link say what discovery found', async ({ page }) => {
	await searchFor(page, 'hou-dist-01');
	await expect(details(page).getByRole('heading', { name: 'Discovery' })).toBeVisible();
	await expect(
		details(page).getByText(/documented links confirmed|did not answer the latest run/)
	).toBeVisible();

	// A link's is a part that opens, whose line says how it was seen.
	await searchFor(page, 'ME-595185');
	await details(page)
		.locator('summary', { hasText: /^Discovery(: | \(1\))/ })
		.click();
	await expect(
		details(page).getByText(/^(Confirmed|Seen elsewhere|Not seen|Down, so not seen|Not checked)$/)
	).toBeVisible();
});

test('the d key and search both open discovery', async ({ page }) => {
	await page.getByRole('combobox', { name: 'Search' }).fill('lldp');
	await expect(page.getByRole('option').first()).toContainText(
		'Discovery against the documentation'
	);
	await page.keyboard.press('Enter');
	await expect(discovery(page)).toBeVisible();
	await page.keyboard.press('d');
	await expect(discovery(page)).toHaveCount(0);
});

test('discovery goes on the map, and Back takes it off again', async ({ page }) => {
	const legend = page.getByLabel('Legend');
	await page.keyboard.press('d');
	// The device on another's port that is in the topology: the others are
	// the renamed switch's old hostname and the WAN optimizer.
	await discovery(page)
		.getByRole('button', { name: /^Another device on/ })
		.filter({ hasNotText: 'not in the topology' })
		.click();
	await expect(page).toHaveURL(/discovery=1/);
	await expect(legend.getByText('Seen, not documented')).toBeVisible();
	await expect(legend.getByText('Documented, not seen as documented')).toBeVisible();
	await expect(discovery(page).getByRole('button', { name: 'Show on the map' })).toHaveAttribute(
		'aria-pressed',
		'true'
	);
	// Every view draws it.
	for (const key of ['2', '3', '1']) {
		await page.keyboard.press(key);
		await expect(legend.getByText('Seen, not documented')).toBeVisible();
	}
	await page.goBack();
	await page.goBack();
	await page.goBack();
	await page.goBack();
	await expect(legend.getByText('Seen, not documented')).toBeHidden();
	await page.goForward();
	await expect(legend.getByText('Seen, not documented')).toBeVisible();
	await discovery(page).getByRole('button', { name: 'Show on the map' }).click();
	await expect(legend.getByText('Seen, not documented')).toBeHidden();
	await expect(page).not.toHaveURL(/discovery=1/);

	await page.goto('/?discovery=1');
	await expect(legend.getByText('Seen, not documented')).toBeVisible();
});

test('a link down because it is cabled elsewhere says so', async ({ page }) => {
	await page.keyboard.press('l');
	await expect(page.getByText(/simulated · as of/)).toBeVisible();
	// The simulated cable to the other switch of the pair leaves its documented
	// port down: a lasting problem, unless a fault joins it in an outage now.
	const problem = page
		.getByRole('region', { name: 'Problems' })
		.getByRole('button', { name: /^dal-dist-01 – dal-acc-05 down/ });
	if ((await problem.count()) === 0) return;
	// And only while this run of discovery has a finding on the link.
	const found = (await (await page.request.get('/api/discovery')).json()) as {
		findings: { link: string | null }[];
	};
	test.skip(
		!found.findings.some((f) => f.link?.includes('dal-dist-01') && f.link.includes('dal-acc-05')),
		'Discovery has no finding on the link now'
	);
	await problem.click();
	const impact = page.getByRole('region', { name: 'Impact' });
	await expect(impact.getByText(/^Discovery$/)).toBeVisible();
	await expect(impact.getByText(/seen: dal-dist-02/)).toBeVisible();
	await impact.getByRole('button', { name: 'Show on the map' }).click();
	await expect(page).toHaveURL(/discovery=1/);
});

test('discovery follows the time slider, and says when each finding was seen', async ({ page }) => {
	await page.keyboard.press('l');
	await expect(page.getByText(/simulated · as of/)).toBeVisible();
	await page.keyboard.press('d');
	const header = discovery(page).getByText(/LLDP and CDP at/);
	await expect(header).not.toContainText('replaying');
	// As far back as history has been worked out, at least.
	await expect(discovery(page).locator('.when').first()).toHaveText(/^Seen (since|until|.* – )/);
	const now = await header.textContent();
	// Half an hour back: two runs earlier.
	for (let i = 0; i < 6; i++) await page.keyboard.press('[');
	await expect(header).toContainText('(replaying)');
	await expect(header).not.toHaveText(now ?? '');
	await expect(discovery(page).locator('button.finding').first()).toBeVisible();
});

test('the page reads discovery again while the server works out its history', async ({ page }) => {
	// For a moment, the server says history is not complete, as it does after
	// an override changes. Findings seen earlier may be missing until it is, so
	// the page asks again within seconds, not at its next check minutes later.
	let first = 0;
	const reads: number[] = [];
	await page.route('**/api/discovery', async (route) => {
		const response = await route.fetch();
		const now = Date.now();
		first ||= now;
		reads.push(now - first);
		const json = { ...(await response.json()), history_complete: now - first >= 1_500 };
		await route.fulfill({ response, json });
	});
	await page.reload();
	await expect(page.getByText('5 sites · 52 devices · 106 links')).toBeVisible();
	await expect.poll(() => reads.some((ms) => ms >= 2_000), { timeout: 10_000 }).toBe(true);
	await page.unrouteAll({ behavior: 'ignoreErrors' });
});
