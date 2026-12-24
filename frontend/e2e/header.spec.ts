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
