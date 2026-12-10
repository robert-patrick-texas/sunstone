import { expect, test, type Page } from '@playwright/test';

const details = (page: Page) => page.getByRole('complementary', { name: 'Details' });
const impact = (page: Page) => page.getByRole('region', { name: 'Impact' });
const problems = (page: Page) => page.getByRole('region', { name: 'Problems' });

async function open(page: Page, path = '/'): Promise<void> {
	await page.goto(path);
	await expect(page.getByText('5 sites · 52 devices · 106 links')).toBeVisible();
}

/** A datetime-local value some minutes from now, in UTC. */
function minutesFromNow(minutes: number): string {
	return new Date(Date.now() + minutes * 60_000).toISOString().slice(0, 16);
}

test('maintenance on a switch is checked first, then shown as planned work', async ({ page }) => {
	// Times in UTC, which has no hour that comes twice, so the times typed are
	// the moments meant at any time of year.
	await open(page, '/?zone=UTC');
	await page.getByRole('combobox', { name: 'Search' }).fill('dal-dist-01');
	await page.keyboard.press('Enter');
	await details(page).getByRole('button', { name: 'Plan maintenance…' }).click();

	const form = page.getByRole('form', { name: 'Plan maintenance' });
	await form.getByLabel('What').fill('Replace line card');
	// Opened ten minutes ago, so the work is under way now.
	await form.getByLabel('Starts').fill(minutesFromNow(-10));
	await form.getByLabel('Ends').fill(minutesFromNow(50));
	// Each time names the zone it is read in.
	await expect(form.getByLabel(/^\s*Starts\s+UTC\s*$/)).toBeVisible();
	await expect(form.getByLabel(/^\s*Ends\s+UTC\s*$/)).toBeVisible();
	await form.getByLabel('Your name').fill('Pat');
	await form.getByRole('button', { name: 'Check impact' }).click();
	await expect(impact(page).getByText('6 devices at DAL depend on dal-dist-02')).toBeVisible();
	await form.getByRole('button', { name: 'Save' }).click();

	const maintenance = page.getByRole('region', { name: 'Maintenance' });
	await expect(maintenance.getByText('Open now (1)')).toBeVisible();
	await expect(maintenance.getByText('Replace line card')).toBeVisible();
	await expect(details(page).getByText('Open now')).toBeVisible();

	// Live, the simulator takes the switch down, and the problem says why. If
	// the simulator has a neighbor down too, the two are one outage, which the
	// work only partly accounts for, so it is not marked planned.
	await page.getByRole('button', { name: 'Live' }).click();
	await page.getByRole('tab', { name: /^Problems/ }).click();
	const alone = problems(page).getByRole('button', { name: /^dal-dist-01 down/ });
	const joined = problems(page).getByRole('button', { name: /reach stops at .*dal-dist-01/ });
	await expect(alone.or(joined)).toBeVisible();
	if (await alone.count()) await expect(alone).toContainText('Planned: Replace line card');
	else await expect(joined).not.toContainText('Planned');

	// Deleting asks once more.
	await page.getByRole('tab', { name: /^Maintenance/ }).click();
	await maintenance.getByRole('button', { name: 'Delete' }).click();
	await maintenance.getByRole('button', { name: 'Really delete?' }).click();
	await expect(maintenance.getByText('Replace line card')).toHaveCount(0);
});

test('a problem is acknowledged with a note, then the acknowledgement withdrawn', async ({
	page
}) => {
	await open(page);
	await page.getByRole('button', { name: 'Live' }).click();
	// A device unreachable, never one of the networks listed above the problems.
	const first = problems(page)
		.locator('h3:has-text("Unreachable") + ul')
		.getByRole('button')
		.first();
	const title = (await first.locator('.title').textContent()) ?? '';
	await first.click();
	await impact(page).getByLabel('Note').fill('Carrier ticket 4411');
	await impact(page).getByLabel('Your name').fill('Pat');
	await impact(page).getByRole('button', { name: 'Acknowledge' }).click();

	await expect(impact(page).getByText(/Pat since .*: Carrier ticket 4411/)).toBeVisible();
	const acked = problems(page).getByRole('button', { name: new RegExp(title) });
	await expect(acked).toContainText('On it: Pat · Carrier ticket 4411');

	await impact(page).getByRole('button', { name: 'Withdraw' }).click();
	await expect(acked).not.toContainText('On it');
	await expect(impact(page).getByRole('button', { name: 'Acknowledge' })).toBeVisible();
});
