/**
 * Named networks, transports, tunnels, and fabrics, on the layered sample.
 */
import { expect, test, type Locator, type Page } from '@playwright/test';

const details = (page: Page) => page.getByRole('complementary', { name: 'Details' });
const heading = (page: Page) => details(page).getByRole('heading', { level: 2 });
/** A network's row in a "what if" answer, by its name alone: others' notes name it too. */
const networkRow = (impact: Locator, name: string) =>
	impact.getByRole('row').filter({ has: impact.page().getByRole('cell', { name, exact: true }) });

/** Open a part of the details that folds; it stays open on the next of the same kind. */
const openPart = (page: Page, name: string) =>
	details(page)
		.locator('summary', { hasText: new RegExp(`^${name}`) })
		.click();

async function searchFor(page: Page, text: string): Promise<void> {
	await page.getByRole('combobox', { name: 'Search' }).fill(text);
	await page.keyboard.press('Enter');
}

test.beforeEach(async ({ page }) => {
	await page.goto('/');
	await expect(page.getByText(/^23 sites · 117 devices/)).toBeVisible();
});

test('a network found by search is shown in every view and in the link', async ({ page }) => {
	await searchFor(page, 'grey');
	await expect(heading(page)).toHaveText('grey');
	await expect(details(page).getByText('Rides', { exact: true })).toBeVisible();
	await expect(details(page).getByRole('button', { name: 'blue2' })).toBeVisible();
	await expect(details(page).getByRole('button', { name: 'red-alpha' })).toBeVisible();
	// The header shows which networks are shown, and the link carries them.
	await expect(page.getByRole('button', { name: 'grey', exact: true })).toBeVisible();
	await expect(page).toHaveURL(/network=grey/);
	await expect(page).toHaveURL(/select=network:grey/);
	await expect(page.getByText('Over another')).toBeVisible();
});

test('the logical view shows a network over what it rides', async ({ page }) => {
	await page.getByRole('button', { name: 'Logical' }).click();
	await expect(page.getByRole('status')).toHaveText(/All networks · \d+ sites/);
	await page.getByRole('button', { name: 'Networks', exact: true }).click();
	const menu = page.getByRole('dialog', { name: 'Networks' });
	await menu.getByRole('listitem').filter({ hasText: 'red-alpha' }).getByRole('checkbox').check();
	await expect(page.getByRole('status')).toHaveText(
		'red-alpha · over grey, blue, blue2, black, faintly · 5 sites'
	);
	await page.getByLabel('Show what they ride').uncheck();
	await expect(page.getByRole('status')).toHaveText('red-alpha · 5 sites');
	await expect(page).toHaveURL(/view=logical/);
	await expect(page).toHaveURL(/network=red-alpha/);
});

test('a site without coordinates is placed by its address, or needs a location', async ({
	page
}) => {
	await expect(page.getByText('1 needs location')).toBeVisible();
	await searchFor(page, 'Annex');
	await expect(heading(page)).toHaveText('ANX · Annex');
	await expect(details(page).getByText('South · Needs location', { exact: true })).toBeVisible();
	await searchFor(page, 'New Orleans');
	await expect(heading(page)).toHaveText('MSY · New Orleans');
	await expect(details(page).getByText(/Approximate: from New Orleans, LA/)).toBeVisible();
	await searchFor(page, 'Tulsa');
	await expect(heading(page)).toHaveText('TUL · Tulsa');
	await expect(details(page).getByText(/Approximate: from ZIP 74103/)).toBeVisible();
});

test('a device is found by its host name and DNS name, and shows both', async ({ page }) => {
	await searchFor(page, 'dal-wan-01.dal.example.net');
	await expect(heading(page)).toHaveText('dal-wan-01');
	await expect(details(page).getByText('DAL-WAN-01', { exact: true })).toBeVisible();
	await expect(
		details(page).getByText('dal-wan-01.dal.example.net', { exact: true })
	).toBeVisible();
});

test('a transport lists its circuits, and a circuit names its transport', async ({ page }) => {
	await searchFor(page, 'INET');
	await expect(heading(page)).toHaveText('INET');
	await expect(details(page).getByText('Outside the boundary')).toBeVisible();
	await expect(details(page).getByText(/from 20 sites/)).toBeVisible();
	await details(page).getByRole('row').filter({ hasText: 'hou-wsw-02 Gi0/0/1' }).click();
	await expect(heading(page)).toHaveText('hou-wsw-02 – INET');
	// A circuit's ends are its A and Z sides, as carriers name them.
	await expect(details(page).getByRole('columnheader', { name: 'A side' })).toBeVisible();
	await expect(details(page).getByRole('columnheader', { name: 'Z side' })).toBeVisible();
	// What it is for at the edge, and what LLDP and CDP show across it.
	await openPart(page, 'Connection');
	await expect(details(page).getByText('Transit, Egress')).toBeVisible();
	await expect(details(page).getByText("The provider's equipment")).toBeVisible();
	await expect(details(page).getByRole('button', { name: 'INET' })).toBeVisible();
	await details(page).getByRole('button', { name: 'INET' }).click();
	await expect(heading(page)).toHaveText('INET');
});

test("a tenant's encryptor is outside the boundary, at a grey site", async ({ page }) => {
	await searchFor(page, 'alpha-tpa-1');
	await expect(heading(page)).toHaveText('alpha-tpa-1');
	await expect(details(page).getByText('known from our end only')).toBeVisible();
	await expect(details(page).getByRole('button', { name: 'tpa-gsw-01' })).toBeVisible();
	await details(page).getByRole('button', { name: 'Alpha', exact: true }).click();
	await expect(heading(page)).toHaveText('Alpha');
	await expect(details(page).getByRole('button', { name: 'red-alpha' })).toBeVisible();
});

test('a fabric lists its hubs and spokes', async ({ page }) => {
	await searchFor(page, 'DMVPN-INET');
	await expect(heading(page)).toHaveText('DMVPN-INET');
	await expect(details(page).getByText('Hubs and spokes, spoke to spoke on demand')).toBeVisible();
	await expect(details(page).getByRole('row').filter({ hasText: 'hub' })).toHaveCount(2);
});

test("a cable's ends are its A and B ends", async ({ page }) => {
	await searchFor(page, 'tpa-wsw-01');
	await details(page).getByRole('row').filter({ hasText: 'tpa-gry-01' }).click();
	await expect(heading(page)).toHaveText('tpa-wsw-01 – tpa-gry-01');
	await expect(details(page).getByRole('columnheader', { name: 'A end' })).toBeVisible();
	await expect(details(page).getByRole('columnheader', { name: 'B end' })).toBeVisible();
});

test('with live state, networks say whether they work, and why', async ({ page }) => {
	// A moment when grey, or a network it rides, needs someone: at quiet ones none does.
	const { at, found } = await momentWith(
		page,
		(at) => `/api/status?at=${encodeURIComponent(at)}`,
		(answer: { networks: { name: string; status: string }[] }) =>
			answer.networks.find(
				(n) => ['grey', 'blue', 'blue2', 'black'].includes(n.name) && n.status !== 'operational'
			)
	);
	const moment = encodeURIComponent(at);
	await page.goto(`/?live=1&at=${moment}&network=grey&select=network:grey`);
	await expect(details(page).getByText(/\d+ of 10 sites reached/)).toBeVisible();
	await page.locator('summary', { hasText: /^Networks \(\d+\): / }).click();
	await expect(
		page.getByRole('button', { name: new RegExp(`^${found.name} ${found.status}`) })
	).toBeVisible();
	await page.getByRole('button', { name: /^grey/ }).first().click();
	const menu = page.getByRole('dialog', { name: 'Networks' });
	await expect(menu.getByText(/^(Operational\*?|Degraded|Offline)$/).first()).toBeVisible();
});

test('what if a WAN switch fails, through every network it reaches', async ({ page }) => {
	await page.goto('/?select=device:hou-wsw-01');
	await details(page).getByRole('button', { name: 'What if it fails?' }).click();
	const impact = details(page).getByRole('region', { name: 'Impact' });
	await expect(networkRow(impact, 'black')).toContainText('2 of 4 circuits at HOU');
	await expect(networkRow(impact, 'blue')).toContainText('Stays up, over black degraded at HOU');
	await expect(networkRow(impact, 'grey')).toContainText('Operational*');
});

test('a carrier failing takes all its circuits, and the tunnels over them', async ({ page }) => {
	const circuit = 'links:dal-wan-02:gigabitethernet0/0/0--transport:Mesa MPLS';
	await page.goto(`/?select=${encodeURIComponent(circuit)}`);
	await details(page).getByRole('button', { name: 'What if Mesa Carrier fails?' }).click();
	const impact = details(page).getByRole('region', { name: 'Impact' });
	// Its E-LAN and E-Lines too: corp's MACsec over the E-LAN goes with its MPLS.
	await expect(impact.getByText('Mesa Carrier (24 circuits)')).toBeVisible();
	await expect(networkRow(impact, 'corp')).toContainText(
		'32 of 62 tunnels · BNA, FTW, and MEM cut off'
	);
	await expect(networkRow(impact, 'blue2')).toContainText('Offline');
	await expect(page).toHaveURL(/fail=carrier:Mesa\+Carrier/);
	// Showing the networks that lose tunnels draws them lost on the map.
	await impact.getByRole('button', { name: 'Show their tunnels' }).click();
	await expect(page).toHaveURL(/network=/);
});

test('a circuit offers what if for each of its carriers, the local ones too', async ({ page }) => {
	// A carrier failing takes every circuit it is on, as the main carrier or another.
	const topology = (await (await page.request.get('/api/topology')).json()) as {
		links: { circuit?: { carrier: string; carriers: { carrier: string }[] } | null }[];
	};
	const onIt = topology.links.filter(({ circuit }) =>
		[circuit?.carrier, ...(circuit?.carriers ?? []).map((c) => c.carrier)].includes('Pecos Bell')
	);
	await searchFor(page, 'AUS-SAT-01');
	await expect(heading(page)).toHaveText('aus-wan-01 – sat-wan-02');
	await expect(
		details(page).getByRole('button', { name: 'What if Mesa Carrier fails?' })
	).toBeVisible();
	await expect(
		details(page).getByRole('button', { name: 'What if Gulf Coast Bell fails?' })
	).toBeVisible();
	await details(page).getByRole('button', { name: 'What if Pecos Bell fails?' }).click();
	const impact = details(page).getByRole('region', { name: 'Impact' });
	const circuits = `${onIt.length} circuit${onIt.length === 1 ? '' : 's'}`;
	await expect(impact.getByText(`Pecos Bell (${circuits})`)).toBeVisible();
	await expect(page).toHaveURL(/fail=carrier:Pecos\+Bell/);
});

test("a network's shared risks, and what one of them failing does", async ({ page }) => {
	await searchFor(page, 'grey');
	await expect(heading(page)).toHaveText('grey');
	await expect(details(page).getByRole('heading', { name: 'Shared risk (15)' })).toBeVisible();
	const first = details(page).locator('table.risks tr').first();
	await expect(first).toContainText('Northwind Fiber');
	await expect(first).toContainText('6 of 15 tunnels · cuts off ATL, CLT, and RDU');
	await first.getByRole('button', { name: 'What if Northwind Fiber fails' }).click();
	const impact = details(page).getByRole('region', { name: 'Impact' });
	await expect(impact.getByText('Northwind Fiber (8 circuits)')).toBeVisible();
	await expect(networkRow(impact, 'grey')).toContainText('6 of 15 tunnels');
	// A tunnel's details name what it shares with which others.
	await page.goto('/?select=tunnel:GREY-HOU-DAL');
	const shared = details(page).locator('table.risks tr').filter({ hasText: 'hou-blu-01' });
	await expect(shared).toContainText('with GREY-HOU-IAD · cuts off HOU');
});

/** A recent moment, every 15 minutes back over the day, where `wanted` finds something. */
async function momentWith<A, T>(
	page: Page,
	ask: (at: string) => string,
	wanted: (answer: A) => T | undefined
): Promise<{ at: string; found: T }> {
	const now = Date.parse((await (await page.request.get('/api/state')).json()).generated_at);
	for (let minutes = 0; minutes < 24 * 60; minutes += 15) {
		const at = new Date(now - minutes * 60_000).toISOString();
		const found = wanted((await (await page.request.get(ask(at))).json()) as A);
		if (found !== undefined) return { at, found };
	}
	throw new Error('no moment in the day has it');
}

interface Lost {
	network: string | null;
	tunnels_lost: string[];
	links_lost: string[];
	sites_lost: string[];
}

test('a problem says what fixing it would bring back to each network', async ({ page }) => {
	// The page counts only the links lost that the topology has.
	const topology = (await (await page.request.get('/api/topology')).json()) as {
		links: { id: string }[];
	};
	const links = new Set(topology.links.map((l) => l.id));
	const { at, found } = await momentWith(
		page,
		(at) => `/api/problems?at=${encodeURIComponent(at)}`,
		(answer: { problems: { id: string; networks: Lost[] }[] }) =>
			answer.problems.find((p) =>
				// The list names the first three networks that lose anything.
				p.networks
					.filter(
						(n) =>
							n.network !== null &&
							(n.tunnels_lost.length ||
								n.links_lost.some((id) => links.has(id)) ||
								n.sites_lost.length)
					)
					.slice(0, 3)
					.some((n) => n.tunnels_lost.length || n.sites_lost.length)
			)?.id
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}`);
	const problem = page
		.getByRole('region', { name: 'Problems' })
		.locator(`[data-problem="${found}"]`);
	// The list names each network it takes something from, and what.
	await expect(problem).toContainText(/[\w-]+: .*(tunnel|cut off)/);
	await problem.click();
	const impact = details(page).getByRole('region', { name: 'Impact' });
	await expect(impact.getByRole('heading', { name: /^Networks \(\d+\)$/ })).toBeVisible();
	await expect(impact.getByText('What fixing it would bring back to each network')).toBeVisible();
});

test('with live state, shared risk counts what is down, new risks first', async ({ page }) => {
	const { at, found } = await momentWith(
		page,
		(at) => `/api/risks?at=${encodeURIComponent(at)}`,
		(answer: { networks: { network: string; risks: { new: boolean }[] }[] }) =>
			answer.networks.find((n) => n.risks.some((r) => r.new))?.network
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}&select=network:${found}`);
	await expect(heading(page)).toHaveText(found);
	await expect(
		details(page).getByText(/^With what is down at .*, only what is still up counts/)
	).toBeVisible();
	await expect(
		details(page).locator('table.risks tr').first().getByText('New', { exact: true })
	).toBeVisible();
});

test('problems follow the networks chosen, by kind or by region', async ({ page }) => {
	const { at, found: total } = await momentWith(
		page,
		(at) => `/api/problems?at=${encodeURIComponent(at)}`,
		(answer: { problems: unknown[] }) =>
			answer.problems.length >= 2 ? answer.problems.length : undefined
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}&network=grey`);
	const panel = page.getByRole('region', { name: 'Problems' });
	await panel.getByRole('button', { name: 'By region' }).click();
	await expect(panel.getByRole('button', { name: 'By region' })).toHaveAttribute(
		'aria-pressed',
		'true'
	);
	// Grey's own regions, after any high-priority problems on their own; every
	// problem is listed under one, or counted as elsewhere.
	const regions = panel.getByRole('heading', {
		name: /^(High priority|grey-west|grey-east|No region) \(\d+\)$/
	});
	await expect(regions.first()).toBeVisible();
	const listed = (await regions.allTextContents()).reduce(
		(n, h) => n + Number(/\((\d+)\)$/.exec(h)?.[1]),
		0
	);
	const note = await panel.getByText(/^\d+ not in grey\.$/).allTextContents();
	expect(listed + Number(/^\d+/.exec(note[0] ?? '0')?.[0])).toBe(total);
	// Only grey, and what it rides (blue, blue2, black), among the networks.
	const networks = panel.locator('summary', { hasText: 'Networks (' });
	if (await networks.count()) await networks.click();
	await expect(
		panel.getByRole('button', { name: /^(corp|dci|red-alpha|red-bravo|partners) / })
	).toHaveCount(0);
	// The next problem is the first listed.
	await page.keyboard.press('j');
	const first = regions.first().locator('xpath=following-sibling::ul[1]//button').first();
	await expect(first).toHaveAttribute('aria-pressed', 'true');
});

test('events keep to the networks chosen, and to a region', async ({ page }) => {
	await page.goto('/?live=1&network=grey');
	await page.getByRole('tab', { name: /^Events/ }).click();
	const events = page.getByRole('region', { name: 'Events' });
	const region = events.getByRole('combobox', { name: 'Region' });
	await expect(region.locator('option')).toHaveText(['All regions', 'grey-west', 'grey-east']);
	await region.selectOption('grey-west');
	const titles = events.locator('li button > span');
	await expect(titles.first()).toBeVisible();
	// Rows of a device or a site name it first: each must be in the west.
	const west = ['DAL', 'HOU', 'OKC', 'TPA'];
	for (const title of await titles.allTextContents()) {
		const site =
			/^([a-z]{3})-[a-z]/.exec(title)?.[1]?.toUpperCase() ?? /^([A-Z]{3}): /.exec(title)?.[1];
		if (site) expect(west, title).toContain(site);
	}
});

test("a site's details give its status in each network there", async ({ page }) => {
	await page.goto('/?live=1&select=site:DAL');
	await openPart(page, 'Networks \\(\\d+\\)');
	const table = details(page).locator('table.site-networks');
	await expect(table.getByRole('row').first()).toContainText('Enterprise');
	const grey = networkRow(table, 'grey');
	await expect(grey).toContainText(/Operational\*?|Degraded|Offline/);
	await grey.click();
	await expect(heading(page)).toHaveText('grey');
});

test('the logical view draws the tunnels spokes have built to each other', async ({ page }) => {
	const { at, found } = await momentWith(
		page,
		(at) => `/api/state?at=${encodeURIComponent(at)}`,
		(state: { tunnels: { network: string; dynamic: boolean; status: string }[] }) => {
			const built = state.tunnels.filter(
				(t) => t.network === 'corp' && t.dynamic && t.status === 'up'
			);
			return built.length ? built.length : undefined;
		}
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}&view=logical&network=corp`);
	await expect(page.getByRole('status').filter({ hasText: 'corp' })).toContainText(
		`· ${found} spoke to spoke now`
	);
});

test("a network's details say what kind of place is not working", async ({ page }) => {
	const { at, found } = await momentWith(
		page,
		(at) => `/api/status?at=${encodeURIComponent(at)}`,
		(report: { networks: { network: string; groups: { kind: string; name: string }[] }[] }) => {
			for (const n of report.networks) {
				const place = n.groups.find((g) => g.kind === 'location');
				if (place) return { network: n.network, name: place.name };
			}
			return undefined;
		}
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}&select=network:${found.network}`);
	await expect(
		details(page)
			.getByRole('cell', { name: `${found.name} location`, exact: true })
			.first()
	).toBeVisible();
});

test('a circuit says what it is for at the edge, and the IDs it goes by', async ({ page }) => {
	// A circuit with our CID, the carrier's, and a local carrier's at each side.
	await searchFor(page, 'AUS-SAT-01');
	await expect(heading(page)).toHaveText('aus-wan-01 – sat-wan-02');
	await openPart(page, 'Connection');
	const facts = details(page).locator('dd');
	await expect(facts.filter({ hasText: 'AUS-SAT-01' })).toBeVisible();
	await expect(facts.filter({ hasText: 'ME-502327' })).toBeVisible();
	const others = facts.filter({ hasText: 'Pecos Bell · local exchange · A side · 12/KXFU/204411' });
	await expect(others).toContainText('Gulf Coast Bell · local exchange · Z side · 31/KQGS/558120');
	await expect(details(page).getByText('Carrier circuit · Mesa Carrier')).toBeVisible();
	await expect(details(page).getByText('implied by the far end')).toBeVisible();
	// The research network: peering at IAD, with what that does to the boundary.
	await searchFor(page, 'IAD-REN-01');
	await expect(
		details(page).getByText('Crosses it both ways with a known community')
	).toBeVisible();
	// A circuit no one has given roles yet.
	await page.getByRole('combobox', { name: 'Search' }).fill('tbd');
	await expect(page.getByRole('option').first()).toContainText('Circuit TPA-INET-01');
	await page.keyboard.press('Enter');
	await expect(details(page).getByText('TBD', { exact: true })).toBeVisible();
	// Cross-connects join IAD's halls, each with its cable ID.
	await searchFor(page, 'IAD-C0006');
	await expect(details(page).getByText('Cross-connect · Granite Colo')).toBeVisible();
	// A circuit's type and the rates it is held to.
	await searchFor(page, 'JAX-INET-01');
	await expect(facts.filter({ hasText: /^internet$/ })).toBeVisible();
	await expect(facts.filter({ hasText: '500M down, 100M up · port 1G' })).toBeVisible();
});

interface Comparison {
	findings: { kind: string; title: string; fix: { summary: string } | null }[];
}

test('discovery finds our own devices seeing each other across a peering edge', async ({
	page
}) => {
	const { at } = await momentWith(
		page,
		(at) => `/api/discovery?at=${encodeURIComponent(at)}`,
		(answer: Comparison) =>
			answer.findings.filter((f) => f.kind === 'boundary').length === 2 ? true : undefined
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}`);
	await expect(page.getByText(/^23 sites · 117 devices/)).toBeVisible();
	await page.keyboard.press('d');
	const list = page.getByRole('region', { name: 'Discovery' });
	await expect(
		list.getByRole('heading', { name: 'Our own devices across the boundary (2)' })
	).toBeVisible();
	await expect(list.getByText('dal-wan-01 sees iad-wan-01 across Prairie REN')).toBeVisible();
	await expect(list.getByText(/Circuit IAD-REN-01 is a peering edge/)).toBeVisible();
	await expect(list.getByText(/endpoints on access ports/)).toBeVisible();
});

test('a circuit that does not say what it shows is offered what discovery sees', async ({
	page
}) => {
	const now = (await (await page.request.get('/api/discovery')).json()) as Comparison;
	const title = "Circuit TPA-INET-01 shows the provider's equipment";
	test.skip(
		!now.findings.some((f) => f.title === title),
		'tpa-wsw-01 is not answering discovery now'
	);
	await page.keyboard.press('d');
	const list = page.getByRole('region', { name: 'Discovery' });
	await expect(
		list.getByRole('heading', { name: /^Circuits showing other than they say/ })
	).toBeVisible();
	await list
		.getByRole('button', {
			name: "Fix: Document that Circuit TPA-INET-01 shows the provider's equipment"
		})
		.click();
	const review = page.getByRole('form', { name: 'Review fix' });
	await expect(review.getByText('Does not say what it shows', { exact: true })).toBeVisible();
	await expect(review.getByText("Shows the provider's equipment", { exact: true })).toBeVisible();
});

test("an E-Tree's leaves reach each other only through a root", async ({ page }) => {
	await searchFor(page, 'Harbor E-Tree');
	await expect(heading(page)).toHaveText('Harbor E-Tree');
	await expect(details(page).getByText('E-Tree · MPLS EVPN')).toBeVisible();
	const circuits = details(page).getByRole('row');
	await expect(circuits.filter({ hasText: 'dal-wan-02' })).toContainText('Root');
	await expect(circuits.filter({ hasText: 'mem-wan-01' })).toContainText('Leaf');
	// Memphis and Tulsa are both leaves: the path between them turns at a root.
	await page.goto('/?view=logical&from=mem-wan-01&to=tul-wan-01');
	await expect(heading(page)).toHaveText('Path');
	await expect(
		details(page).getByText('Path 1 via Harbor E-Tree › dal-wan-02 › Harbor E-Tree')
	).toBeVisible();
});

test('a port channel has a CID of its own, and MACsec on each member', async ({ page }) => {
	await page.getByRole('combobox', { name: 'Search' }).fill('DAL-IAD-PO01');
	await expect(page.getByRole('option').first()).toContainText('Port channel DAL-IAD-PO01');
	await page.keyboard.press('Enter');
	await expect(heading(page)).toHaveText('2 links');
	await expect(details(page).getByRole('heading', { name: 'Port channel' })).toBeVisible();
	const members = details(page).getByRole('table').filter({ hasText: 'Member' });
	await expect(members.getByRole('row')).toHaveCount(3);
	await members.getByRole('row').filter({ hasText: 'DAL-IAD-01' }).click();
	await expect(heading(page)).toHaveText('dal-wan-02 – iad-wan-02');
	await openPart(page, 'Connection');
	const facts = details(page).locator('dd');
	await expect(facts.filter({ hasText: 'E-Line · VPWS' })).toBeVisible();
	await expect(facts.filter({ hasText: 'DAL-IAD-PO01 · 2 members' })).toBeVisible();
	// The carrier passes nothing of ours, but LLDP and CDP run inside the MACsec.
	await expect(facts.filter({ hasText: 'LLDP and CDP inside it' })).toBeVisible();
	await expect(facts.filter({ hasText: /^The far end$/ })).toBeVisible();
	await details(page).getByRole('button', { name: 'DCI-MACSEC-1' }).click();
	await expect(heading(page)).toHaveText('DCI-MACSEC-1');
	await expect(details(page).getByText('encrypted on the physical ports')).toBeVisible();
	await expect(
		details(page).getByText('its far end seen proves the encryption works')
	).toBeVisible();
	await expect(details(page).getByRole('button', { name: 'Circuit DAL-IAD-01' })).toBeVisible();
});

interface Checked extends Comparison {
	tunnels: Record<string, string>;
}

test('discovery finds E-Tree leaves that see each other, and a tunnel on another interface', async ({
	page
}) => {
	const { at } = await momentWith(
		page,
		(at) => `/api/discovery?at=${encodeURIComponent(at)}`,
		(answer: Checked) =>
			answer.findings.some((f) => f.kind === 'leaf') &&
			answer.tunnels['BLUE-HOU-IAD'] === 'mismatch'
				? true
				: undefined
	);
	// Replayed, so the run in effect then is the one shown.
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}`);
	await expect(page.getByText(/^23 sites · 117 devices/)).toBeVisible();
	await page.keyboard.press('d');
	const list = page.getByRole('region', { name: 'Discovery' });
	await expect(
		list.getByRole('heading', { name: 'E-Tree leaves that see each other (1)' })
	).toBeVisible();
	await expect(list.getByText('mem-wan-01 sees okc-wan-02 across Harbor E-Tree')).toBeVisible();
	await expect(list.getByText('BLUE-HOU-IAD on another tunnel interface')).toBeVisible();
	await expect(list.getByText(/tunnels confirmed over CDP or inside MACsec/)).toBeVisible();
	// The tunnel's details say what CDP over it shows.
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}&select=tunnel:BLUE-HOU-IAD&discovery=1`);
	await expect(heading(page)).toHaveText('BLUE-HOU-IAD');
	await expect(details(page).getByText('Not as documented')).toBeVisible();
	await expect(details(page).getByText(/sees iad-blu-01 Tunnel112 over CDP/)).toBeVisible();
});

test('a resource lists its members, and a circuit its priority and resources', async ({ page }) => {
	await searchFor(page, 'Global Access');
	await expect(heading(page)).toHaveText('Global Access');
	await expect(details(page).getByText('Ways out to the world at the TIC gateways')).toBeVisible();
	await expect(details(page).getByRole('heading', { name: 'Members (5)' })).toBeVisible();
	// A resource inside another says what it is part of.
	await page.goto('/?select=resource:Nimbus%20Cloud%20access');
	await expect(details(page).getByRole('button', { name: 'Global Access' })).toBeVisible();
	await details(page).getByRole('button', { name: 'Global Access' }).click();
	await expect(heading(page)).toHaveText('Global Access');
	// A member circuit: the enterprise's to answer for, at the default for its role.
	await details(page).getByRole('button', { name: 'DAL-REN-01' }).click();
	await expect(heading(page)).toHaveText('dal-wan-01 – Prairie REN');
	await openPart(page, 'Connection');
	await expect(details(page).getByText('Medium · open, by default')).toBeVisible();
	await expect(details(page).getByRole('button', { name: 'Global Access' })).toBeVisible();
});

test("high is the admins' to set; access is low, its tenant's first", async ({ page }) => {
	await searchFor(page, 'DAL-IAD-01');
	await expect(heading(page)).toHaveText('dal-wan-02 – iad-wan-02');
	await openPart(page, 'Connection');
	await expect(details(page).getByText('High · set on the link')).toBeVisible();
	await searchFor(page, 'DAL-C0022');
	await expect(heading(page)).toHaveText('dal-gsw-01 – alpha-dal-1');
	await expect(details(page).getByText('Low · access, by default')).toBeVisible();
	await expect(details(page).getByText('Alpha (tenant)')).toBeVisible();
});

test('resources not operational are listed after the problems, in a line that opens', async ({
	page
}) => {
	const { at, found } = await momentWith(
		page,
		(at) => `/api/status?at=${encodeURIComponent(at)}`,
		(answer: { resources: { name: string; status: string }[] }) =>
			answer.resources.find((r) => r.status !== 'operational')?.name
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}`);
	const panel = page.getByRole('region', { name: 'Problems' });
	const row = panel.getByRole('button', { name: new RegExp(`^\\W*${found} (degraded|offline)`) });
	const line = panel.locator('summary', { hasText: 'Resources (' });
	await expect(line).toHaveText(/^Resources \(\d+\): (\d+ offline(, )?)?(\d+ degraded)?$/);
	await expect(row).toBeHidden();
	await line.press('Enter');
	await row.click();
	await expect(heading(page)).toHaveText(found);
	await expect(
		details(page)
			.getByText(/^(Degraded|Offline)$/)
			.first()
	).toBeVisible();
});

test('high-priority problems come first, marked High', async ({ page }) => {
	const { at, found } = await momentWith(
		page,
		(at) => `/api/problems?at=${encodeURIComponent(at)}`,
		// Enough of them to scroll, and one that takes something from a network.
		(answer: { problems: { title: string; priority: string; networks: unknown[] }[] }) =>
			answer.problems.length >= 5 && answer.problems.some((p) => p.networks.length > 0)
				? answer.problems.find((p) => p.priority === 'high')?.title
				: undefined
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}`);
	const panel = page.getByRole('region', { name: 'Problems' });
	const first = panel.getByRole('heading', { name: /\(\d+\)$/ }).first();
	await expect(first).toHaveText(/^High priority \(\d+\)$/);
	// The problem's title can also be a network's reason, listed below it.
	const problem = panel.getByRole('button', { name: `High ${found}` }).first();
	await expect(problem.getByText('High', { exact: true })).toBeVisible();
	// What the problems do comes after every one of them.
	const rows = panel.locator('[data-problem], summary');
	const kinds = await rows.evaluateAll((all) => all.map((e) => e.tagName));
	expect(kinds.lastIndexOf('BUTTON')).toBeLessThan(kinds.indexOf('SUMMARY'));

	// On a laptop it starts in the first window, and the map keeps its room.
	const laptops = async () => {
		for (const width of [1351, 1265]) {
			await page.setViewportSize({ width, height: 640 });
			expect((await rows.first().boundingBox())!.y).toBeLessThanOrEqual(260);
			expect((await page.locator('.view').boundingBox())!.width).toBeGreaterThan(0.45 * width);
		}
	};
	await laptops();
	// Also with a line for what is not in the networks chosen, and one for live state that fails.
	await page.getByRole('button', { name: /^Networks/ }).click();
	await page.getByRole('dialog', { name: 'Networks' }).getByRole('checkbox').first().check();
	await page.keyboard.press('Escape');
	await page.route('**/api/state*', (route) => route.fulfill({ status: 503 }));
	await page.getByRole('button', { name: '5 minutes earlier' }).click();
	await expect(page.getByText(/^Live state unavailable: /)).toBeVisible();
	await laptops();
	await page.unrouteAll({ behavior: 'ignoreErrors' });
	// Every problem again, whatever network it belongs to.
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}`);
	await expect(rows.first()).toBeVisible();
	// The tabs stay where they are when the list scrolls and when a problem is open.
	const tabs = page.getByRole('tablist', { name: 'List' });
	await page.setViewportSize({ width: 1265, height: 500 });
	const place = await tabs.boundingBox();
	const scrolled = await page.locator('.side .list').evaluate((list) => {
		list.scrollTop = list.scrollHeight;
		return list.scrollTop;
	});
	expect(scrolled).toBeGreaterThan(0);
	expect(await tabs.boundingBox()).toEqual(place);
	await panel.locator('[data-problem]').last().click();
	await expect(details(page).getByRole('region', { name: 'Impact' })).toBeVisible();
	expect(await tabs.boundingBox()).toEqual(place);
});

test('a problem says since when, and its details follow the order of the work', async ({
	page
}) => {
	interface Found {
		id: string;
		kind: string;
		began: string | null;
		networks: unknown[];
		target: { kind: string };
	}
	const { at, found } = await momentWith(
		page,
		(at) => `/api/problems?at=${encodeURIComponent(at)}`,
		(answer: { problems: Found[] }) =>
			answer.problems.find(
				(p) => p.kind === 'outage' && p.target.kind === 'device' && p.networks.length > 0
			)
	);
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}`);
	const row = page.locator(`[data-problem="${found.id}"]`);
	const when = found.began
		? /Since (\w{3} )?\d\d:\d\d · (\d+ h ?)?(\d+ min)?/
		: /For more than \d+ h/;
	await expect(row).toContainText(when);
	await expect(row).toContainText(/No one on it|On it: |Planned: /);
	await row.click();
	const impact = page.getByRole('region', { name: 'Impact' });
	await expect(impact).toContainText(when);
	await expect(impact).toContainText(/(High|Medium|Low) priority/);
	// The device's state is here, and not a second time below.
	const now = impact.getByRole('group', { name: 'State now' });
	await expect(now.getByRole('table')).toHaveCount(1);
	await expect(details(page).getByRole('columnheader', { name: 'Round trip' })).toHaveCount(1);
	const top = async (part: Locator) => (await part.boundingBox())!.y;
	const call = impact.getByRole('group', { name: 'Paging' });
	const networks = impact.getByRole('heading', { name: /^Networks \(\d+\)$/ });
	expect(await top(now)).toBeLessThan(await top(call));
	expect(await top(call)).toBeLessThan(await top(networks));
	const rows = impact.locator('table.across tr');
	const all = found.networks.length;
	await expect(rows).toHaveCount(Math.min(5, all));
	if (all > 5) {
		await impact.getByRole('button', { name: `Show all ${all}` }).click();
		await expect(rows).toHaveCount(all);
	}
});

test('on the wall, nothing covers the states or the clock', async ({ page }) => {
	for (const width of [1366, 1920]) {
		await page.setViewportSize({ width, height: 768 });
		await page.goto('/?wall=1&dwell=300');
		await expect(page.getByText('Network map')).toBeVisible();
		await expect(page.getByText(/simulated · as of/)).toBeVisible();
		await page.mouse.move(300, 300);
		await page.mouse.move(320, 320);
		const bar = page.locator('.bar');
		const { y, height } = (await bar.boundingBox())!;
		const controls = page.getByRole('toolbar');
		await expect(controls).toBeVisible();
		expect((await controls.boundingBox())!.y).toBeGreaterThanOrEqual(y + height);
		// The name of the view is in the bar, so it covers nothing of the view either.
		await expect(bar.getByText('Network map')).toBeVisible();
		await page.keyboard.press('ArrowRight');
		await expect(bar.getByText('Sites and tiers')).toBeVisible();
		await expect(page.locator('.caption')).toHaveCount(0);
	}
});

test('a replayed moment shows whole in the bar, beside another zone and long names', async ({
	page
}) => {
	const now = Date.parse((await (await page.request.get('/api/state')).json()).generated_at);
	const at = new Date(now - 20 * 60 * 60_000).toISOString();
	const header = page.locator('.app > header');
	const moment = header.getByText(/^simulated · replaying/);
	const names = header.getByRole('button', { name: /^red-alpha, red-bravo/ });
	for (const theme of ['dark', 'military']) {
		await page.evaluate((t) => localStorage.setItem('sunstone.theme', t), theme);
		await page.goto(`/?live=1&at=${at}&zone=America/Chicago&network=red-alpha,red-bravo`);
		await expect(moment).toBeVisible();
		await expect(header.getByRole('button', { name: /not master$/ })).toBeVisible();
		for (const width of [1351, 1265]) {
			await page.setViewportSize({ width, height: 640 });
			expect(await moment.evaluate((e) => e.scrollWidth <= e.clientWidth), theme).toBe(true);
			expect((await header.boundingBox())!.height).toBeLessThanOrEqual(50);
			expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
				true
			);
		}
		// The names narrow, and the button still says them, and the count, in full.
		await expect(names).toHaveAttribute('title', 'red-alpha, red-bravo: shown in every view');
		// In a window too narrow for all of it the bar wraps: nothing is pushed out.
		for (const width of [1240, 1239, 1230, 1200, 1199]) {
			await page.setViewportSize({ width, height: 640 });
			const past = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
			expect(past, `${theme} at ${width}`).toBeLessThanOrEqual(0);
			await expect(header.getByRole('button', { name: /^Theme: / })).toBeInViewport({ ratio: 1 });
		}
	}
});

test("a circuit's details start with its state, its load, and its last day", async ({ page }) => {
	await page.setViewportSize({ width: 1351, height: 640 });
	const { at, found } = await momentWith(
		page,
		(at) => `/api/problems?at=${encodeURIComponent(at)}`,
		(answer: { problems: { kind: string; target: { kind: string; ids?: string[] } }[] }) =>
			answer.problems.find((p) => ['congested', 'busy'].includes(p.kind))?.target.ids?.[0]
	);
	await page.goto(
		`/?live=1&at=${encodeURIComponent(at)}&select=links:${encodeURIComponent(found)}`
	);
	const panel = details(page).getByRole('region', { name: 'Selection' });
	await expect(panel.getByText(/^\W*(Congested, 95%|Busy, 80%) or more$/)).toBeVisible();
	await expect(panel.getByText(/^(Since |For more than |Just began)/)).toBeVisible();
	// Its load each way, in figures.
	await expect(panel.locator('dd b')).toHaveText([/^\d+%$/, /^\d+%$/]);
	const chart = panel.locator('figure');
	const { y, height } = (await chart.boundingBox())!;
	expect(y + height).toBeLessThanOrEqual(600);
	// Whom to call, then its two ends.
	const top = async (part: Locator) => (await part.boundingBox())!.y;
	expect(await top(panel.getByRole('heading', { name: 'On call' }))).toBeGreaterThan(y);
	const ends = panel.getByRole('columnheader', { name: /^(A|Z|B) (side|end)$/ }).first();
	expect(await top(ends)).toBeGreaterThan(
		await top(panel.getByRole('heading', { name: 'On call' }))
	);
	// The rest is folded, each part with its count, and opens by keyboard.
	const facts = panel.locator('summary', { hasText: /^Connection \(\d+\)$/ });
	await expect(panel.getByText('Responsible')).toBeHidden();
	await facts.press('Enter');
	await expect(panel.getByText('Responsible')).toBeVisible();
	await expect(panel.locator('summary').last()).toHaveText(/^Overrides/);
});

test("a site's details name what is down there, since when, and its circuits", async ({ page }) => {
	// A whole branch down: the most names there can be above its circuits. Only
	// the devices that someone watches can be seen to be down.
	interface Found {
		wrong: Record<string, unknown>;
		problems: {
			title: string;
			target: { kind: string; id?: string };
			impact: { failed: { devices: string[] }; cut_off: string[] } | null;
		}[];
	}
	const { at, found } = await momentWith(
		page,
		(at) => `/api/problems?at=${encodeURIComponent(at)}`,
		(answer: Found) =>
			answer.problems.find(
				({ title, impact }) =>
					title.endsWith(' cut off') &&
					[...(impact?.failed.devices ?? []), ...(impact?.cut_off ?? [])].filter(
						(d) => d in answer.wrong
					).length > 3
			)?.target.id
	);
	// With planned work open there, which accounts for all of it. Only the page is told of it:
	// a window on the server would change what is down for every other test.
	const hour = 60 * 60_000;
	const planned = {
		id: 'w1',
		title: 'Power work',
		start: new Date(Date.parse(at) - hour).toISOString(),
		end: new Date(Date.parse(at) + hour).toISOString(),
		targets: [{ kind: 'site', id: found }],
		note: '',
		by: 'Pat',
		saved_at: at
	};
	await page.route('**/api/maintenance', (route) => route.fulfill({ json: [planned] }));
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}&select=site:${found}`);
	const panel = details(page).getByRole('region', { name: 'Selection' });
	// Beside the state, in the first window, so it does not read as an outage.
	const state = panel.locator('.line').first();
	await expect(state).toContainText('Offline');
	await expect(state.getByText('Planned: Power work')).toBeInViewport({ ratio: 1 });
	const wrong = panel.getByRole('list', { name: 'Not as they should be' }).getByRole('listitem');
	await expect(wrong).toHaveCount(3);
	await expect(wrong.first()).toContainText(/Down · (Since |For more than |Just began)/);
	const circuits = panel.locator('table.circuits');
	for (const width of [1351, 1265]) {
		await page.setViewportSize({ width, height: 640 });
		const { y, height } = (await circuits.boundingBox())!;
		expect(y + height).toBeLessThanOrEqual(600);
		// Each circuit is one row, and nothing scrolls sideways.
		for (const row of await circuits.locator('tbody tr').all()) {
			expect((await row.boundingBox())!.height).toBeLessThan(30);
		}
		expect(await details(page).evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(true);
	}
	await panel
		.getByRole('button', { name: /^Show all \d+$/ })
		.first()
		.click();
	expect(await wrong.count()).toBeGreaterThan(3);
	// Its devices, worst first, each one press away and with its state in words.
	const devices = panel.locator('ul.devices li');
	await expect(devices.first().getByRole('img')).toHaveAccessibleName('Down');
	const name = (await devices.first().getByRole('button').textContent())!.trim();
	await devices.first().getByRole('button').click();
	await expect(heading(page)).toHaveText(name);
	await page.unrouteAll({ behavior: 'ignoreErrors' });
});

test('a site that works says which of its networks are down there, and opens them', async ({
	page
}) => {
	interface Standing {
		name: string;
		network: string | null;
		groups: { kind: string; id: string; status: string }[];
	}
	// Operational in the whole network, and offline in a named one.
	const { at, found } = await momentWith(
		page,
		(at) => `/api/status?at=${encodeURIComponent(at)}`,
		({ whole, networks }: { whole: Standing; networks: Standing[] }) => {
			const bad = new Set(whole.groups.filter((g) => g.kind === 'site').map((g) => g.id));
			for (const { name, groups } of networks) {
				const site = groups.find(
					(g) => g.kind === 'site' && g.status === 'offline' && !bad.has(g.id)
				);
				if (site) return { site: site.id, network: name };
			}
			return undefined;
		}
	);
	await page.setViewportSize({ width: 1351, height: 640 });
	await page.goto(`/?live=1&at=${encodeURIComponent(at)}&select=site:${found.site}`);
	const panel = details(page).getByRole('region', { name: 'Selection' });
	await expect(panel.locator('.line').first()).toContainText('Operational');
	const down = panel.getByRole('button', { name: / offline/ });
	await expect(down).toBeInViewport({ ratio: 1 });
	await expect(down).toHaveAttribute('title', new RegExp(`\\b${found.network}\\b.* offline`));
	const row = networkRow(panel, found.network);
	await expect(row).toBeHidden();
	await down.press('Enter');
	await expect(row).toContainText('Offline');
	const line = panel.locator('summary', { hasText: /^Networks \(/ });
	await expect(line).toBeFocused();
	await expect(line).toBeInViewport();
	// Closed again by whoever reads, a press opens it once more.
	await line.click();
	await expect(row).toBeHidden();
	await down.click();
	await expect(row).toBeVisible();
});
