import { expect, test, type Page } from '@playwright/test';

const details = (page: Page) => page.getByRole('complementary', { name: 'Details' });
const impact = (page: Page) => page.getByRole('region', { name: 'Impact' });

async function searchFor(page: Page, text: string): Promise<void> {
	await page.getByRole('combobox', { name: 'Search' }).fill(text);
	await page.keyboard.press('Enter');
}

test('a link shows someone else the same view, selection, and path', async ({ page }) => {
	await page.goto('/');
	await expect(page.getByText('5 sites · 52 devices · 106 links')).toBeVisible();
	await page.getByRole('button', { name: 'Hierarchy' }).click();
	await searchFor(page, 'dal-acc-01');
	await details(page).getByRole('button', { name: 'Path from here' }).click();
	await searchFor(page, 'hou-acc-02');
	await expect(page).toHaveURL(/view=hierarchy/);
	await expect(page).toHaveURL(/from=dal-acc-01&to=hou-acc-02/);

	const other = await page.context().newPage();
	await other.goto(page.url());
	await expect(other.getByRole('button', { name: 'Hierarchy' })).toHaveAttribute(
		'aria-pressed',
		'true'
	);
	const path = other.getByRole('region', { name: 'Path' });
	await expect(path).toContainText('dal-acc-01 → hou-acc-02');
	await expect(details(other).getByRole('heading', { name: 'hou-acc-02' })).toBeVisible();
});

test('a link opens a "what if" and a replayed moment again', async ({ page }) => {
	await page.goto('/?fail=device:dal-dist-01&fail=device:dal-dist-02');
	await expect(impact(page).getByRole('heading', { name: 'What if these fail' })).toBeVisible();
	await expect(impact(page).getByText('Cut off (6)')).toBeVisible();

	const hourAgo = new Date(Date.now() - 60 * 60_000);
	hourAgo.setUTCSeconds(0, 0);
	await page.goto(`/?live=1&at=${hourAgo.toISOString()}&select=device:dal-core-01`);
	await expect(page.getByText(/simulated · replaying/)).toBeVisible();
	await expect(details(page).getByRole('heading', { name: 'dal-core-01' })).toBeVisible();
});

test('a link shows times in the zone it names, and a new visit in the master zone', async ({
	page
}) => {
	const hourAgo = new Date(Date.now() - 60 * 60_000);
	hourAgo.setUTCSeconds(0, 0);
	// The replayed moment as the slider reads it out in a zone: `14:05 CST · 1 h 0 min ago`.
	const replayed = (zone: string, name: string) => {
		const time = new Intl.DateTimeFormat('en-US', {
			timeZone: zone,
			hour: '2-digit',
			minute: '2-digit',
			hourCycle: 'h23'
		}).format(hourAgo);
		return new RegExp(`^(\\w{3} )?${time} ${name} · `);
	};
	await page.goto(`/?live=1&at=${hourAgo.toISOString()}&select=site:DAL&zone=America/Chicago`);
	const slider = page
		.getByRole('group', { name: 'Time' })
		.getByRole('slider', { name: 'Moment to show' });
	await expect(slider).toHaveAttribute('aria-valuetext', replayed('America/Chicago', 'C[SD]T'));
	// The page's markup puts a line break and tabs between the time and its zone.
	const local = details(page).getByText(/^\d\d:\d\d\s+C[SD]T · America\/Chicago$/);
	await expect(local).toBeVisible();

	// The master zone comes first, then the selected site's.
	await page.getByRole('button', { name: /^C[SD]T · not master$/ }).click();
	const menu = page.getByRole('dialog', { name: 'Time zone' });
	await expect(menu.getByRole('button')).toHaveText([
		/E[SD]T\s+America\/New_York\s+master/,
		/C[SD]T\s+America\/Chicago\s+DAL/
	]);
	await menu.getByRole('button', { name: /America\/New_York/ }).click();
	await expect(slider).toHaveAttribute('aria-valuetext', replayed('America/New_York', 'E[SD]T'));
	await expect(page).not.toHaveURL(/zone=/);
	// A site's local time stays its own.
	await expect(local).toBeVisible();

	// On the master zone the header warns of nothing: the choice is under More, which has the focus.
	const other = page.getByRole('button', { name: /not master$/ });
	await expect(other).toHaveCount(0);
	const more = page.getByRole('button', { name: 'More', exact: true });
	await expect(more).toBeFocused();

	// Escape closes the menu and leaves the selection; so does moving the focus away.
	const choices = page.getByRole('dialog', { name: 'More' });
	await page.keyboard.press('Enter');
	await expect(choices).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(choices).toBeHidden();
	await expect(more).toBeFocused();
	await expect(local).toBeVisible();
	await more.click();
	await page.getByRole('combobox', { name: 'Search' }).focus();
	await expect(choices).toBeHidden();

	await more.click();
	await choices.getByRole('button', { name: /^Time zone: E[SD]T$/ }).click();
	await choices
		.getByRole('group', { name: 'Time zone' })
		.getByRole('button', { name: /America\/Chicago/ })
		.click();
	await expect(page).toHaveURL(/zone=America\/Chicago/);
	await expect(choices).toBeHidden();
	await expect(other).toBeVisible();
	await page.goto('/');
	await more.click();
	await expect(choices.getByRole('button', { name: /^Time zone: E[SD]T$/ })).toBeVisible();
	await expect(other).toHaveCount(0);
});

test('the wall display moves on by itself, steps with the keys, and leaves with Escape', async ({
	page
}) => {
	await page.goto('/?wall=1&dwell=5');
	await expect(page.getByText('Network map')).toBeVisible();
	await expect(page.getByText(/simulated · as of/)).toBeVisible();
	await expect(page.getByText('Sites and tiers')).toBeVisible({ timeout: 10_000 });
	// The simulated network always has a device down, so there is a problem to show.
	await page.keyboard.press('ArrowRight');
	await expect(page.getByText(/^Problem 1 of \d+ · at /)).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('button', { name: 'More', exact: true })).toBeVisible();
	await expect(page).not.toHaveURL(/wall=1/);
});
