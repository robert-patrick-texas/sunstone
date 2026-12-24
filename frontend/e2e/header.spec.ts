import { expect, test } from '@playwright/test';

test('with Live on, the top bar is one row on a laptop in every theme', async ({ page }) => {
	await page.goto('/?live=1');
	const moment = page.locator('header').getByText(/^simulated · as of/);
	await expect(moment).toBeVisible();
	const header = page.locator('.app > header');
	for (const theme of ['light', 'dark', 'america', 'energy', 'federal', 'military', 'texas']) {
		await page.evaluate((t) => localStorage.setItem('sunstone.theme', t), theme);
		await page.reload();
		await expect(moment).toBeVisible();
		for (const width of [1351, 1265]) {
			await page.setViewportSize({ width, height: 640 });
			expect((await header.boundingBox())!.height, `${theme} at ${width}`).toBeLessThanOrEqual(50);
			// Whole, not cut short; and nothing goes past the window.
			expect(await moment.evaluate((e) => e.scrollWidth <= e.clientWidth), theme).toBe(true);
			expect(
				await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
				`${theme} at ${width}`
			).toBe(true);
		}
	}
	for (const name of ['Geographic', 'Hierarchy', 'Topology', 'Logical', 'More']) {
		await expect(header.getByRole('button', { name, exact: true })).toBeInViewport();
	}
	await expect(header.getByRole('button', { name: /^Handover/ })).toBeInViewport();
	await expect(header.getByRole('button', { name: /^Problems \d+$/ })).toBeInViewport();
});

test('the lists close with their own button, and Problems goes to the problems', async ({
	page
}) => {
	await page.goto('/');
	await expect(page.getByText('5 sites · 52 devices · 106 links')).toBeVisible();
	const lists = page.getByRole('complementary', { name: 'Lists' });
	const close = lists.getByRole('button', { name: 'Close the lists' });
	// With Live off, nothing else in sight closes them.
	await page.keyboard.press('m');
	await expect(lists).toBeVisible();
	await close.click();
	await expect(lists).toHaveCount(0);
	await expect(page.getByRole('button', { name: 'More', exact: true })).toBeFocused();

	await page.goto('/?live=1');
	const problems = page.locator('header').getByRole('button', { name: /^Problems/ });
	const tab = (name: RegExp) => lists.getByRole('tab', { name });
	await expect(problems).toHaveAttribute('aria-pressed', 'true');
	await tab(/^Events/).click();
	await expect(problems).toHaveAttribute('aria-pressed', 'true');
	await tab(/^On call/).click();
	await expect(problems).toHaveAttribute('aria-pressed', 'false');
	// From another list, it goes to the problems; from its own, it closes.
	await problems.click();
	await expect(tab(/^Problems/)).toHaveAttribute('aria-selected', 'true');
	await expect(problems).toHaveAttribute('aria-pressed', 'true');
	await problems.click();
	await expect(lists).toHaveCount(0);
	await problems.click();
	await close.click();
	await expect(problems).toBeFocused();
});

test('in a low window, as when zoomed in, the tabs scroll away with the list', async ({ page }) => {
	await page.setViewportSize({ width: 633, height: 320 });
	await page.goto('/?live=1');
	const lists = page.getByRole('complementary', { name: 'Lists' });
	const first = lists.locator('[data-problem]').first();
	await first.evaluate((e) => e.scrollIntoView({ block: 'start' }));
	await expect(lists.getByRole('tablist')).not.toBeInViewport();
	const [row, panel] = [(await first.boundingBox())!, (await lists.boundingBox())!];
	expect(row.y).toBeGreaterThanOrEqual(panel.y - 1);
	expect(row.y + Math.min(row.height, 60)).toBeLessThanOrEqual(panel.y + panel.height);
});

test('More opens by keyboard, runs what it offers, and says that a link is copied', async ({
	page,
	context
}) => {
	await context.grantPermissions(['clipboard-read', 'clipboard-write']);
	await page.goto('/');
	const more = page.getByRole('button', { name: 'More', exact: true });
	await more.focus();
	await page.keyboard.press('Enter');
	const menu = page.getByRole('dialog', { name: 'More' });
	await expect(menu.getByRole('button')).toHaveText([
		/^Maintenance( \d+)?m$/,
		/^On callo$/,
		/^Copy linkc$/,
		/^Wall display$/,
		/^Time zone: E[SD]T$/,
		/^Keyboard shortcuts\?$/
	]);
	await page.keyboard.press('Tab');
	await page.keyboard.press('Tab');
	await expect(menu.getByRole('button', { name: 'On call' })).toBeFocused();
	await page.keyboard.press('Enter');
	await expect(menu).toBeHidden();
	await expect(more).toBeFocused();
	await expect(page.getByRole('region', { name: 'On call' })).toBeVisible();

	await more.click();
	await menu.getByRole('button', { name: 'Copy link' }).click();
	await expect(page.getByText('Link copied')).toBeVisible();
	expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(page.url());

	// In a narrow window the bar takes more rows, and the menu stays inside.
	await page.setViewportSize({ width: 700, height: 640 });
	await more.click();
	const place = (await menu.boundingBox())!;
	expect(place.x).toBeGreaterThanOrEqual(0);
	expect(place.x + place.width).toBeLessThanOrEqual(700);
});

test('when live state fails, a line under the bar says why, and the bar stays one row', async ({
	page
}) => {
	await page.route('**/api/state*', (route) => route.fulfill({ status: 503 }));
	await page.setViewportSize({ width: 1265, height: 640 });
	await page.goto('/?live=1');
	await expect(page.getByRole('alert')).toHaveText(/^Live state unavailable: .*503/);
	const header = page.locator('.app > header');
	await expect(header.getByText('No live state')).toBeVisible();
	expect((await header.boundingBox())!.height).toBeLessThanOrEqual(50);
	await page.unrouteAll({ behavior: 'ignoreErrors' });
});
