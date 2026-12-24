/**
 * Themes: the menu, what the browser keeps of the choice, and what follows it.
 * On the small sample, with no live state, so the hour changes nothing here.
 */
import { expect, test, type Page } from '@playwright/test';

const button = (page: Page) => page.getByRole('button', { name: /^Theme: / });
const menu = (page: Page) => page.getByRole('menu', { name: 'Theme' });
const option = (page: Page, name: string) =>
	menu(page).getByRole('menuitemradio', { name, exact: true });
const view = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const heading = (page: Page) =>
	page.getByRole('complementary', { name: 'Details' }).getByRole('heading', { level: 2 });
/** The theme on the page: the one its colors come from. */
const shown = (page: Page) => page.evaluate(() => window.theme.shown);
/** The color behind everything, as the browser works it out. */
const behind = (page: Page) => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
/** What this browser keeps of the choice. */
const kept = (page: Page) => page.evaluate(() => localStorage.getItem('sunstone.theme'));

async function open(page: Page, address = '/'): Promise<void> {
	await page.goto(address);
	await expect(page.getByText('5 sites · 52 devices · 106 links')).toBeVisible();
}

async function choose(page: Page, name: string): Promise<void> {
	await button(page).click();
	await option(page, name).click();
	await expect(menu(page)).toBeHidden();
	await expect(button(page)).toHaveAccessibleName(`Theme: ${name}`);
}

/** Nothing is drawn before there is a body: note the theme as it appears. */
async function noteFirst(page: Page): Promise<() => Promise<string | undefined>> {
	await page.addInitScript(() => {
		new MutationObserver((_, watching) => {
			if (!document.body) return;
			watching.disconnect();
			Object.assign(window, { atFirst: document.documentElement.dataset['theme'] });
		}).observe(document, { childList: true, subtree: true });
	});
	return () => page.evaluate(() => (window as { atFirst?: string }).atFirst);
}

test('Dark at first, whatever the device prefers, unless it is to match the device', async ({
	page
}) => {
	await page.emulateMedia({ colorScheme: 'light' });
	await open(page);
	await expect(button(page)).toHaveAccessibleName('Theme: Dark');
	expect(await shown(page)).toBe('dark');
	const dark = await behind(page);

	await choose(page, 'Match system');
	expect(await shown(page)).toBe('light');
	expect(await behind(page)).not.toBe(dark);
	await page.emulateMedia({ colorScheme: 'dark' });
	await expect.poll(() => shown(page)).toBe('dark');
	expect(await behind(page)).toBe(dark);
});

test('the choice stays after a reload, from before anything is drawn', async ({ page }) => {
	const atFirst = await noteFirst(page);
	await open(page);
	expect(await atFirst()).toBe('dark');
	const dark = await behind(page);

	await choose(page, 'Texas');
	const texas = await behind(page);
	expect(texas).not.toBe(dark);
	await page.reload();
	await expect(button(page)).toHaveAccessibleName('Theme: Texas');
	expect(await atFirst()).toBe('texas');
	expect(await behind(page)).toBe(texas);

	// The browser keeps it, and nothing else does: no cookie, and not the link.
	expect(await kept(page)).toBe('texas');
	expect(await page.context().cookies()).toEqual([]);
	expect(page.url()).not.toMatch(/theme|texas/);
});

test('t opens the menu, and the keys of the page wait while it is open', async ({ page }) => {
	await open(page);
	await page.getByRole('combobox', { name: 'Search' }).fill('dal-core-01');
	await page.keyboard.press('Enter');
	await expect(heading(page)).toHaveText('dal-core-01');

	await page.keyboard.press('t');
	await expect(menu(page)).toBeVisible();
	await expect(button(page)).toBeFocused();
	// On the button and in the menu, neither 2 nor l does what it does on the page.
	await page.keyboard.press('2');
	await page.keyboard.press('ArrowDown');
	await expect(option(page, 'Dark')).toBeFocused();
	await page.keyboard.press('l');
	await expect(view(page, 'Geographic')).toHaveAttribute('aria-pressed', 'true');
	await expect(view(page, 'Live')).toHaveAttribute('aria-pressed', 'false');

	// Escape closes the menu alone, and leaves the theme and the selection.
	await page.keyboard.press('Escape');
	await expect(menu(page)).toBeHidden();
	await expect(button(page)).toBeFocused();
	await expect(heading(page)).toHaveText('dal-core-01');
	expect(await shown(page)).toBe('dark');

	await page.keyboard.press('t');
	await expect(menu(page)).toBeVisible();
	await page.keyboard.press('ArrowDown');
	await page.keyboard.press('ArrowDown');
	await expect(option(page, 'America')).toBeFocused();
	await page.keyboard.press('Enter');
	await expect(menu(page)).toBeHidden();
	await expect(button(page)).toHaveAccessibleName('Theme: America');
	// And the keys of the page work again.
	await page.keyboard.press('2');
	await expect(view(page, 'Hierarchy')).toHaveAttribute('aria-pressed', 'true');
});

test('search finds the theme menu, and a click there leaves it open', async ({ page }) => {
	await open(page);
	await page.getByRole('combobox', { name: 'Search' }).fill('dark');
	const found = page.getByRole('listbox', { name: 'Search results' }).getByRole('option');
	await expect(found.first()).toContainText('Theme menu');
	await expect(found.first().locator('kbd')).toHaveText('t');
	await found.first().click();
	await expect(menu(page)).toBeVisible();
	await expect(button(page)).toBeFocused();
	await option(page, 'Federal').click();
	expect(await shown(page)).toBe('federal');
});

test('with storage blocked, there is no theme menu, and no key or command for it', async ({
	page
}) => {
	await page.addInitScript(() => {
		Object.defineProperty(window, 'localStorage', {
			get: () => {
				throw new DOMException('Storage is blocked', 'SecurityError');
			}
		});
	});
	await open(page);
	await expect(page.locator('theme-menu')).toBeHidden();
	expect(await shown(page)).toBe('dark');

	await page.keyboard.press('t');
	await expect(menu(page)).toHaveCount(0);
	await page.getByRole('combobox', { name: 'Search' }).fill('theme menu');
	await expect(page.getByText('Nothing matches')).toBeVisible();
	await page.keyboard.press('Escape');
	await page.getByRole('button', { name: 'More', exact: true }).click();
	await page.getByRole('button', { name: 'Keyboard shortcuts' }).click();
	const help = page.getByRole('dialog', { name: 'Keyboard shortcuts' });
	await expect(help.getByText('Hierarchy view')).toBeVisible();
	await expect(help.getByText('Theme menu')).toHaveCount(0);
});

test('the wall display is Dark, and gives the choice back when it closes', async ({ page }) => {
	const atFirst = await noteFirst(page);
	await open(page);
	const dark = await behind(page);
	await choose(page, 'Light');
	const light = await behind(page);

	await page.goto('/?wall=1');
	await expect(page.getByText('Network map')).toBeVisible();
	expect(await atFirst()).toBe('dark');
	await expect(button(page)).toHaveCount(0);
	expect(await shown(page)).toBe('dark');
	expect(await behind(page)).toBe(dark);
	expect(await kept(page)).toBe('light');

	await page.keyboard.press('Escape');
	await expect(button(page)).toHaveAccessibleName('Theme: Light');
	expect(await shown(page)).toBe('light');
	expect(await behind(page)).toBe(light);
});

test('a graph takes the new colors, and keeps its layout and selection', async ({ page }) => {
	/** What Cytoscape draws: where each node is, what is marked, and one node's colors. */
	const drawn = () =>
		page.locator('.graph').evaluate((container) => {
			const { cy } = (container as unknown as { _cyreg: { cy: import('cytoscape').Core } })._cyreg;
			const selected = cy.getElementById('dal-core-01');
			return {
				kept: {
					zoom: cy.zoom(),
					pan: { ...cy.pan() },
					places: cy.nodes().map((n) => [n.id(), n.position('x'), n.position('y')]),
					marks: cy.elements().map((e) => [e.id(), e.classes()])
				},
				colors: [selected.style('color'), selected.style('border-color')] as string[]
			};
		});
	await open(page, '/?view=topology&select=device:dal-core-01');
	await expect(page.getByRole('status')).toHaveText('5 sites, 5 expanded');
	// The layout moves into place: wait until two looks in a row are the same.
	let before = await drawn();
	await expect
		.poll(
			async () => {
				const last = before;
				before = await drawn();
				return JSON.stringify(last.kept) === JSON.stringify(before.kept);
			},
			{ intervals: [500] }
		)
		.toBe(true);
	expect(before.kept.marks).toContainEqual(['dal-core-01', expect.arrayContaining(['selected'])]);

	await choose(page, 'Light');
	await expect.poll(async () => (await drawn()).colors).not.toEqual(before.colors);
	expect((await drawn()).kept).toEqual(before.kept);
	await expect(heading(page)).toHaveText('dal-core-01');
});

test('the map takes the light or dark style, and draws the network on it again', async ({
	page
}) => {
	// Stand in for the tile service: a style with nothing in it but where its letters are.
	const asked: string[] = [];
	await page.route('https://tiles.openfreemap.org/**', async (route) => {
		const [, kind = '', name = ''] = new URL(route.request().url()).pathname.split('/');
		asked.push(`${kind} ${name}`);
		const glyphs = `https://tiles.openfreemap.org/letters/${name}/{fontstack}/{range}`;
		if (kind === 'styles')
			await route.fulfill({ json: { version: 8, glyphs, sources: {}, layers: [] } });
		else await route.fulfill({ body: '' });
	});
	const styles = () => asked.filter((a) => a.startsWith('styles'));
	// Dallas is in the middle of the map: the pointer finds it only where it is drawn. A
	// click would find it too, but it also flies the map there: past the zoom where a site
	// gives way to its devices, which a busy host reaches before the next click.
	const findsDallas = async () => {
		const map = page.getByRole('region', { name: 'Map', exact: true });
		const cursor = () => map.evaluate((canvas) => canvas.style.cursor);
		const { x, y, width, height } = (await map.boundingBox())!;
		// West of every site there is nothing, so the last answer is not taken for the next.
		await page.mouse.move(x + 8, y + height / 2);
		await expect.poll(cursor).toBe('');
		let nudge = 0;
		await expect
			.poll(async () => {
				nudge = 1 - nudge;
				await page.mouse.move(x + width / 2 + nudge, y + height / 2);
				return cursor();
			})
			.toBe('pointer');
	};
	await open(page, '/?map=-96.7970,32.7767,6');
	// Our labels ask for letters once they are drawn on a style.
	await expect.poll(() => asked).toContain('letters dark');
	await findsDallas();

	await choose(page, 'Light');
	await expect.poll(() => asked).toContain('letters positron');
	await findsDallas();
	await choose(page, 'Federal');
	await findsDallas();
	await page.mouse.down();
	await page.mouse.up();
	await expect(heading(page)).toHaveText(/^DAL/);
	expect(styles()).toEqual(['styles dark', 'styles positron']);
});
