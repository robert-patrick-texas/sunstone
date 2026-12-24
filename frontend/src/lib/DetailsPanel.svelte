<!--
@component
Details of the current selection: a device and its neighbors, a site and
its WAN links, or a set of links. With live state, also health, round-trip
times from each monitoring position, and load on each link. Above it, the
shortest paths between two devices when a path is shown, hop by hop with
interfaces; or the impact being shown, of a problem or of "what if"
failures, with what the failures do to each named network they reach and to
each resource. A problem reads in the order of the work: since when it has
been there and its priority, taking it on, paging and opening an incident,
how what it is about is now, whom to call, what fixing it would bring back,
then everything it touches, the first few of each until asked for all. A
device's priority, and each member's of a port channel, say how urgent its
cables and circuits are. With live state, charts of the
last day: round trip to a device, load on each of its links, and load on a
selected link; clicking a chart replays that moment. Names in the panel are
links that select and bring that item into view, by the names they go by
here. Each device, site, link, and port channel lists its overrides, to make,
renew, or withdraw them, and says what they do: its name in the topology
under a new one, its other names, tags, and labels, what is hidden, and the
fields locked. A site with a zone of its own, and each device there, shows
the local time there.
-->
<script lang="ts">
	import { tick } from 'svelte';
	import { lineDetail, networkLine, resourceLine, type ResourceImpact } from './across.ts';
	import type { NetworkImpact, Problem, ProblemSpan } from './api/analysis.ts';
	import type { RiskReport } from './api/risks.ts';
	import type { Change } from './api/changes.ts';
	import type { Comparison } from './api/discovery.ts';
	import type { OnCall, Ownership } from './api/oncall.ts';
	import { acknowledge, unacknowledge, type Window } from './api/operations.ts';
	import { joinIncident, openIncident, type IncidentSummary } from './api/incidents.ts';
	import { fetchHistory, type DeviceHistory, type InterfaceHistory } from './api/state.ts';
	import type { Link } from './api/topology.ts';
	import type { StatusReport } from './api/status.ts';
	import { span } from './maintenance.ts';
	import type { Impact } from './impact.ts';
	import { deviceHealth, HEALTH_LABEL, type LiveIndex } from './live.ts';
	import { linksBetween, type PathResult } from './paths.ts';
	import {
		rememberName,
		clearPath,
		select,
		showDiscovery,
		showNeighborhood,
		startPath,
		topo,
		ui,
		isPhysical,
		type Failure,
		type Selection
	} from './state.svelte.ts';
	import {
		beyondLink,
		deviceLink,
		follow,
		healthBadge,
		load,
		loadAt,
		planButton,
		siteLink,
		whatIf
	} from './DetailParts.svelte';
	import LayerDetails from './LayerDetails.svelte';
	import LinkDetails from './LinkDetails.svelte';
	import LinkNow from './LinkNow.svelte';
	import LocalTime from './LocalTime.svelte';
	import MaintenanceFor from './MaintenanceFor.svelte';
	import ShowAll, { FOLD } from './ShowAll.svelte';
	import SiteDetails from './SiteDetails.svelte';
	import SiteNow from './SiteNow.svelte';
	import { statusInk } from './status.ts';
	import { layersOf } from './layers.ts';
	import DiscoveryFor from './DiscoveryFor.svelte';
	import { circuitsOf } from './connections.ts';
	import { PRIORITY_LABEL } from './priorities.ts';
	import OnCallFor from './OnCallFor.svelte';
	import OverridesFor, { deviceHidden, facts, locked, overridden } from './OverridesFor.svelte';
	import { named, shown, target } from './overrides.svelte.ts';
	import PageButton from './PageButton.svelte';
	import { answers } from './problem-kinds.ts';
	import Routing from './Routing.svelte';
	import { sinceWhen } from './since.ts';
	import Spark from './Spark.svelte';
	import { depthColor, HEALTH_COLOR, ROLE_COLOR, SERIES_COLOR } from './theme.svelte.ts';
	import TimeChart from './TimeChart.svelte';
	import { clock } from './time.svelte.ts';
	import {
		compareNatural,
		deviceEnds,
		isDeviceEnd,
		formatSpeed,
		linkName,
		neighborsOf,
		plural,
		ROLE_LABEL,
		shortInterface,
		siteOf,
		type TopologyIndex
	} from './topology.ts';
	import { writeItem } from './url.ts';
	import { siteZone } from './zones.ts';

	const {
		index,
		path,
		impact,
		problem,
		span: problemSpan = null,
		whatIfNetworks = [],
		whatIfResources = [],
		whatIfProblem,
		risks = null,
		windows,
		onchange,
		live,
		oncall,
		ownership,
		comparison,
		changes,
		incidents,
		status = null
	}: {
		index: TopologyIndex;
		path: PathResult | null;
		impact: Impact | null;
		problem: Problem | null;
		/** The time the problem's start is told in. */
		span?: ProblemSpan | null;
		/** What the "what if" failures do to the whole network and each named network. */
		whatIfNetworks?: NetworkImpact[];
		/** Each resource whose status or reasons the "what if" failures change. */
		whatIfResources?: ResourceImpact[];
		/** Why the "what if" impact could not be worked out, if it could not. */
		whatIfProblem: string | null;
		/** Each named network's shared risks. */
		risks?: RiskReport | null;
		windows: Window[];
		/** Called after a problem is acknowledged or paged, or that is withdrawn. */
		onchange: () => void;
		live: LiveIndex | null;
		/** Who is on call, or null without an on-call directory. */
		oncall: OnCall | null;
		ownership: Ownership | null;
		/** The latest discovery run, against the documentation. */
		comparison: Comparison | null;
		/** Fixes accepted into the documentation, and findings marked expected, newest first. */
		changes: Change[];
		/** Every incident, newest first, for adding a problem to one. */
		incidents: IncidentSummary[];
		/** Every network's status, while live state is shown. */
		status?: StatusReport | null;
	} = $props();

	/** Most groups of exposed devices a "what if" lists one by one. */
	const MAX_GROUPS = 8;
	/** The lists of a problem shown whole, by the problem's id and the list's name. */
	let whole = $state<Record<string, boolean>>({});

	let ackNote = $state('');
	let ackProblem = $state<string | null>(null);
	/** What to call an incident opened from the problem shown: its title, unless changed. */
	let incidentTitle = $derived(named(problem?.title ?? ''));
	let incidentProblem = $state<string | null>(null);
	const openIncidents = $derived(incidents.filter((i) => i.status !== 'closed'));

	async function ack(e: SubmitEvent, id: string): Promise<void> {
		e.preventDefault();
		rememberName(ui.person.trim());
		try {
			await acknowledge(id, ackNote, ui.person);
			ackNote = '';
			ackProblem = null;
			onchange();
		} catch (err) {
			ackProblem = err instanceof Error ? err.message : String(err);
		}
	}

	/** Open an incident from a problem, or add it to one, then show the incident. */
	async function toIncident(e: SubmitEvent | null, id: string, number?: number): Promise<void> {
		e?.preventDefault();
		rememberName(ui.person.trim());
		try {
			const made = number
				? await joinIncident(number, id, ui.person)
				: await openIncident(id, incidentTitle, ui.person);
			incidentProblem = null;
			onchange();
			ui.incident = made.number;
		} catch (err) {
			incidentProblem = err instanceof Error ? err.message : String(err);
		}
	}

	async function withdraw(id: string): Promise<void> {
		try {
			await unacknowledge(id);
			ackProblem = null;
			onchange();
		} catch (err) {
			ackProblem = err instanceof Error ? err.message : String(err);
		}
	}

	function minutesAgo(iso: string): string {
		return `${Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60_000))} min ago`;
	}

	// Devices, sites, and links; and the rest (networks, transports, tunnels,
	// and so on), which have details of their own.
	const selection = $derived(ui.selection && isPhysical(ui.selection) ? ui.selection : null);
	const layer = $derived(ui.selection && !isPhysical(ui.selection) ? ui.selection : null);
	const replayed = $derived(ui.at ? Date.parse(ui.at) : null);
	/** Whether the selection is what the problem shown is about, whose state now is in the problem's part. */
	const problemsOwn = $derived(
		problem !== null &&
			!path &&
			!ui.pathFrom &&
			!ui.whatIf.length &&
			selection !== null &&
			writeItem(selection) === writeItem(problem.target)
	);

	let siteDetails = $state<ReturnType<typeof SiteDetails>>();

	/** Open the networks in a site's details, with the site selected if it is not. */
	async function showNetworksAt(code: string): Promise<void> {
		if (selection?.kind !== 'site' || selection.id !== code) select({ kind: 'site', id: code });
		await tick();
		siteDetails?.showNetworks();
	}

	/** That a device of an outage answers all the same, which the core reaches over no documented path. */
	const answering = $derived(live && problem ? answers(live, problem) : null);

	// The zone of the site selected, or of the device's site, for its local time.
	const local = $derived(siteZone(index, selection));
	/** History is fetched again this often while the same device stays selected. */
	const HISTORY_REFRESH_MS = 5 * 60_000;
	const DOWN = $derived({ label: 'Down', color: HEALTH_COLOR.down });
	const NODATA = $derived({ label: 'No data', color: HEALTH_COLOR.nodata });
	const LOSS = $derived({ label: 'Packet loss', color: HEALTH_COLOR.degraded });

	// The device whose last day to chart: the selected device, or the end of
	// the selected link that the source monitors.
	const historyDevice = $derived.by(() => {
		if (!live || !selection) return null;
		if (selection.kind === 'device') return live.devices.has(selection.id) ? selection.id : null;
		if (selection.kind !== 'links' || selection.ids.length !== 1) return null;
		const link = index.links.get(selection.ids[0] ?? '');
		const ends = link ? deviceEnds(link).map((e) => e.device) : [];
		return ends.find((d) => live.devices.has(d)) ?? null;
	});
	let history = $state.raw<DeviceHistory | null>(null);
	let historyProblem = $state<string | null>(null);

	$effect(() => {
		const device = historyDevice;
		history = null;
		historyProblem = null;
		if (!device) return;
		let stopped = false;
		const load = async () => {
			try {
				const found = await fetchHistory(device);
				if (!stopped) history = found;
			} catch (e) {
				if (!stopped) historyProblem = e instanceof Error ? e.message : String(e);
			}
		};
		void load();
		const timer = setInterval(load, HISTORY_REFRESH_MS);
		return () => {
			stopped = true;
			clearInterval(timer);
		};
	});

	function replay(time: number): void {
		ui.at = new Date(time).toISOString();
	}

	/** Down, no data, or packet loss at each step of a device's history. */
	function deviceStrip(h: DeviceHistory) {
		return h.status.map((status, i) => {
			if (status === 'down') return DOWN;
			if (status === 'nodata') return NODATA;
			const lossy = Object.values(h.loss_pct).some((l) => (l[i] ?? 0) > 0);
			return lossy ? LOSS : null;
		});
	}

	/** Load in an interface's busier direction at each step. */
	function busier(h: InterfaceHistory): (number | null)[] {
		return h.in_pct.map((inbound, i) => {
			const outbound = h.out_pct[i] ?? null;
			return inbound === null && outbound === null ? null : Math.max(inbound ?? 0, outbound ?? 0);
		});
	}

	function positionLabel(name: string): string {
		const at = live?.state.positions.find((p) => p.name === name);
		return at ? `${name} (${at.site})` : name;
	}
	/** What a problem's networks say: unlike a "what if", what it takes now. */
	const FIXING =
		'What fixing it would bring back to each network, with everything else still down.';

	function itemName(item: Failure): string {
		if (item.kind === 'device') return shown(item.id);
		if (item.kind === 'site') return `${item.id} (whole site)`;
		if (item.kind === 'carrier') {
			const n = circuitsOf(index.topology, item.id).length;
			return `${item.id} (${plural(n, 'circuit')})`;
		}
		const links = item.ids.flatMap((id) => index.links.get(id) ?? []);
		return links.length === 1 && links[0] ? named(linkName(links[0])) : `${links.length} links`;
	}

	/** A problem's list as shown: its first rows, or all of them once asked for. */
	function folded<T>(rows: T[], list: string): T[] {
		return whole[`${problem?.id} ${list}`] ? rows : rows.slice(0, FOLD);
	}

	function sitesOf(devices: Iterable<string>): string[] {
		return [...new Set([...devices].map((d) => siteOf(index, d)))].sort(compareNatural);
	}

	/** How many of some devices are at each site, most first. */
	function countBySite(devices: Set<string>): [string, number][] {
		const counts = new Map<string, number>();
		for (const d of devices) counts.set(siteOf(index, d), (counts.get(siteOf(index, d)) ?? 0) + 1);
		return [...counts].sort((x, y) => y[1] - x[1] || compareNatural(x[0], y[0]));
	}

	/** Exposed devices grouped by the devices they now depend on, biggest group first. */
	function dependents(exposed: Map<string, string[]>): { chain: string[]; devices: string[] }[] {
		const groups = new Map<string, { chain: string[]; devices: string[] }>();
		for (const [device, chain] of exposed) {
			const key = chain.join(' ');
			const group = groups.get(key) ?? { chain, devices: [] };
			group.devices.push(device);
			groups.set(key, group);
		}
		return [...groups.values()].sort((x, y) => y.devices.length - x.devices.length);
	}

	/** Interfaces of `device` on the given links, with their LAG if bundled; none for a transport. */
	function interfacesOf(links: Link[], device: string): string {
		if (device.startsWith('transport:')) return '';
		const ends = links.map((l) => (l.a.device === device || !isDeviceEnd(l.b) ? l.a : l.b));
		const lag = ends[0]?.lag;
		const names = ends.map((e) => shortInterface(e.interface)).join(', ');
		return lag ? `${names} (${shortInterface(lag)})` : names;
	}

	function showPathInTopology(): void {
		topo.scope = 'path';
		ui.view = 'topology';
	}
</script>

{#snippet deviceNow(name: string)}
	{#if live}
		{const record = $derived(live.devices.get(name))}
		{const health = $derived(deviceHealth(live, name))}
		<p>
			{@render healthBadge(health, HEALTH_LABEL[health])}
			{#if record?.stale}<span class="muted">
					· last reading {minutesAgo(record.observed_at)}
				</span>{/if}
		</p>
		{#if record}
			<table class="reach">
				<thead><tr><th>From</th><th>Round trip</th><th>Loss</th></tr></thead>
				<tbody>
					{#each record.reachability as r (r.position)}
						{const at = $derived(live.state.positions.find((p) => p.name === r.position))}
						<tr>
							<td>{r.position}{at ? ` (${at.site})` : ''}</td>
							<td>{r.rtt_ms === null ? '—' : `${r.rtt_ms.toFixed(1)} ms`}</td>
							<td>{r.loss_pct === null ? '—' : `${r.loss_pct}%`}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{:else}
			<p class="muted">The {live.state.source} source does not watch this device.</p>
		{/if}
		{#if history?.device === name}
			<h3>Last 24 hours</h3>
			<TimeChart
				label="Round trip to {shown(name)} over the last 24 hours"
				start={Date.parse(history.start)}
				step={history.step_s * 1000}
				series={Object.entries(history.rtt_ms).map(([position, values], i) => ({
					label: positionLabel(position),
					color: SERIES_COLOR[i % SERIES_COLOR.length] ?? '',
					values
				}))}
				unit=" ms"
				strip={deviceStrip(history)}
				at={replayed}
				onpick={replay}
			/>
		{:else if historyProblem && historyDevice === name}
			<p class="muted">History unavailable: {historyProblem}</p>
		{/if}
	{/if}
{/snippet}

{#snippet stateNow(item: Selection)}
	{#if item.kind === 'device'}
		{@render deviceNow(item.id)}
	{:else if live && item.kind === 'site'}
		{#key item.id}
			<SiteNow
				{index}
				code={item.id}
				{live}
				{status}
				span={problemSpan}
				{windows}
				onnetworks={() => showNetworksAt(item.id)}
			/>
		{/key}
	{:else if live && item.kind === 'links'}
		{#each item.ids.flatMap((id) => index.links.get(id) ?? []) as link (link.id)}
			{const own = $derived(deviceEnds(link).some((e) => e.device === historyDevice))}
			<LinkNow
				{index}
				{link}
				{live}
				span={problemSpan}
				{windows}
				{history}
				historyProblem={own ? historyProblem : null}
			/>
		{/each}
	{/if}
{/snippet}

{#snippet showAll(count: number, list: string)}
	{const key = $derived(`${problem?.id} ${list}`)}
	<ShowAll {count} bind:whole={() => whole[key] ?? false, (all) => (whole[key] = all)} />
{/snippet}

{#snippet acrossNetworks(networks: NetworkImpact[], fixing: boolean)}
	{const lines = $derived(networks.map((n) => networkLine(index, n, fixing)))}
	{const slices = $derived(layersOf(index).slices)}
	{const hidden = $derived(
		networks.filter(
			(n) => n.network !== null && n.tunnels_lost.length && !ui.networks.includes(n.network)
		)
	)}
	<h3>Networks ({lines.length})</h3>
	{#if fixing}<p class="muted">{FIXING}</p>{/if}
	<table class="across">
		<tbody>
			{#each fixing ? folded(lines, 'networks') : lines as l (l.network ?? '')}
				{const name = $derived(l.network)}
				<tr onclick={() => name !== null && select({ kind: 'network', id: name }, true)}>
					<td class="nowrap">
						{#if name !== null}<span
								class="dot depth"
								style:--depth={depthColor(slices.get(name)?.depth ?? 0)}
							></span>{/if}{l.name}
					</td>
					<td class="nowrap" style:color={statusInk(l.after)}>{l.status}</td>
					<td class="muted">{lineDetail(l)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
	{#if fixing}{@render showAll(lines.length, 'networks')}{/if}
	{#if hidden.length}
		<p class="actions">
			<button
				onclick={() =>
					(ui.networks = [
						...ui.networks,
						...hidden.flatMap((n) => (n.network ? [n.network] : []))
					])}
			>
				Show their tunnels
			</button>
		</p>
	{/if}
{/snippet}

{#snippet acrossResources(resources: ResourceImpact[])}
	<h3>Resources ({resources.length})</h3>
	<table class="across">
		<tbody>
			{#each resources.map(resourceLine) as l (l.name)}
				<tr onclick={() => select({ kind: 'resource', id: l.name }, true)}>
					<td class="nowrap">{l.name}</td>
					<td class="nowrap" style:color={statusInk(l.after)}>{l.status}</td>
					<td class="muted">{l.detail}</td>
				</tr>
			{/each}
		</tbody>
	</table>
{/snippet}

{#snippet consequences(i: Impact)}
	{#if ui.whatIf.length === 0 && i.failed.devices.size}
		{const down = $derived([...i.failed.devices].sort(compareNatural))}
		<h3>Down ({down.length})</h3>
		<p class="names">
			{#each folded(down, 'down') as d (d)}{@render deviceLink(d)}{/each}
		</p>
		{@render showAll(down.length, 'down')}
	{/if}
	{#if i.cutOff.size}
		{const sites = $derived(countBySite(i.cutOff))}
		<h3>Cut off ({i.cutOff.size})</h3>
		<p class="names">
			{#each ui.whatIf.length ? sites : folded(sites, 'cut off') as [site, n] (site)}
				<span>{@render siteLink(site)} {n}</span>
			{/each}
		</p>
		{#if !ui.whatIf.length}{@render showAll(sites.length, 'cut off')}{/if}
	{/if}
	{#if i.exposed.size}
		{const groups = $derived(dependents(i.exposed))}
		<h3>No redundancy left ({i.exposed.size})</h3>
		<ul class="groups">
			{#each ui.whatIf.length ? groups.slice(0, MAX_GROUPS) : folded(groups, 'exposed') as g (g.chain.join(' '))}
				<li>
					{plural(g.devices.length, 'device')} at {sitesOf(g.devices).join(', ')}
					{g.devices.length === 1 ? 'depends' : 'depend'} on
					{#each g.chain as d, j (d)}{j > 0 ? ' and ' : ''}{@render deviceLink(d)}{/each}
				</li>
			{/each}
		</ul>
		{#if !ui.whatIf.length}
			{@render showAll(groups.length, 'exposed')}
		{:else if groups.length > MAX_GROUPS}
			<p class="muted">and {plural(groups.length - MAX_GROUPS, 'more group')}</p>
		{/if}
	{/if}
	{#if i.cutOff.size === 0 && i.exposed.size === 0}
		<p>Nothing else is cut off, and every device keeps a second path to the core.</p>
	{/if}
{/snippet}

{#if selection || layer || path || ui.pathFrom || impact || problem || (ui.whatIf.length && whatIfProblem)}
	<aside class="details" aria-label="Details">
		{#if ui.pathFrom}
			<section class="path" aria-label="Path">
				<h2>Path from {shown(ui.pathFrom)}</h2>
				<p class="muted">Click a device or search for the destination.</p>
				<p class="actions"><button onclick={clearPath}>Cancel</button></p>
			</section>
		{:else if path}
			<section class="path" aria-label="Path">
				<button class="close" onclick={clearPath} aria-label="Clear path">×</button>
				<h2>Path</h2>
				<p>{@render deviceLink(path.from)} → {@render deviceLink(path.to)}</p>
				{#if path.hops === null}
					<p class="muted">No links join these devices, so there is no path.</p>
				{:else}
					<p class="muted">
						{plural(path.hops, 'hop')} by link count ·
						{path.count === 1 ? 'one path' : `${path.count} equal-length paths`}
					</p>
					<p class="actions"><button onclick={showPathInTopology}>Show in topology</button></p>
					{#each path.listed as devices, i (devices.join(' '))}
						<details open={i === 0}>
							<summary>
								Path {i + 1}{devices.length > 2
									? ` via ${devices
											.slice(1, -1)
											.map((d) => shown(d.replace(/^transport:/, '')))
											.join(' › ')}`
									: ''}
							</summary>
							<ol class="hops">
								<!-- Across an E-Tree, a path passes its transport twice. -->
								{#each devices as device, j (`${j} ${device}`)}
									{const next = $derived(devices[j + 1])}
									<li>
										{#if device.startsWith('transport:')}
											{const name = $derived(device.slice('transport:'.length))}
											<button
												class="link"
												onclick={(e) => follow(e, { kind: 'transport', id: name })}
											>
												{name}
											</button>
										{:else}
											{@render deviceLink(device)}
										{/if}
										{#if next}
											{const links = $derived(linksBetween(index, path, device, next))}
											<span class="mono">
												{[interfacesOf(links, device), interfacesOf(links, next)]
													.join(' → ')
													.trim()}
											</span>
										{/if}
									</li>
								{/each}
							</ol>
						</details>
					{/each}
					{#if path.count > path.listed.length}
						<p class="muted">and {path.count - path.listed.length} more</p>
					{/if}
				{/if}
			</section>
		{:else if ui.whatIf.length && whatIfProblem}
			<section class="impact" aria-label="Impact">
				<button class="close" onclick={() => (ui.whatIf = [])} aria-label="Clear what if">×</button>
				<h2>What if</h2>
				<p class="muted">Could not work out what these failures would do: {whatIfProblem}</p>
			</section>
		{:else if impact || problem}
			<section class="impact" aria-label="Impact">
				{#if ui.whatIf.length}
					<button class="close" onclick={() => (ui.whatIf = [])} aria-label="Clear what if">
						×
					</button>
					<h2>What if {ui.whatIf.length === 1 ? 'this fails' : 'these fail'}</h2>
					<ul class="failures">
						{#each ui.whatIf as item, i (JSON.stringify(item))}
							<li>
								{#if item.kind === 'carrier'}
									{itemName(item)}
								{:else}
									<button class="link" onclick={(e) => follow(e, $state.snapshot(item))}>
										{itemName(item)}
									</button>
								{/if}
								<button
									class="remove"
									aria-label="Remove {itemName(item)}"
									onclick={() => ui.whatIf.splice(i, 1)}
								>
									×
								</button>
							</li>
						{/each}
					</ul>
					{#if live}<p class="muted">On top of what live state shows down now.</p>{/if}
				{:else if problem}
					<button
						class="close"
						onclick={() => (ui.problem = null)}
						aria-label="Stop showing impact"
					>
						×
					</button>
					<h2>{named(problem.title)}</h2>
					<p>
						{problemSpan ? `${sinceWhen(problem, problemSpan)} · ` : ''}
						{#if problem.priority === 'high'}
							<b class="high-mark">High priority</b>
						{:else}{PRIORITY_LABEL[problem.priority]} priority{/if}
					</p>
					{#if problem.detail}<p class="muted">{named(problem.detail)}</p>{/if}
					{#each problem.planned as id (id)}
						{const w = $derived(windows.find((x) => x.id === id))}
						<p class="handled">
							<span class="phase open">Planned</span>
							{w ? `${w.title} · ${span(w)} · ${w.by}` : 'Maintenance accounts for it'}
						</p>
					{/each}
					{#if ui.at === null}
						{#if problem.ack}
							<p class="handled">
								<span class="phase ack">On it</span>
								{problem.ack.by} since {clock(problem.ack.at)}{problem.ack.note
									? `: ${problem.ack.note}`
									: ''}
								<button class="link" onclick={() => withdraw(problem.id)}>Withdraw</button>
							</p>
						{:else}
							<form class="ack-form" onsubmit={(e) => ack(e, problem.id)}>
								<input
									bind:value={ackNote}
									maxlength="1000"
									placeholder="What is being done"
									aria-label="Note"
								/>
								<input
									bind:value={ui.person}
									required
									maxlength="64"
									placeholder="Your name"
									aria-label="Your name"
									autocomplete="name"
								/>
								<button type="submit" class="t-primary">Acknowledge</button>
							</form>
						{/if}
						{#if ackProblem}<p class="notice t-message t-error" role="alert">{ackProblem}</p>{/if}
						<PageButton {problem} {oncall} {onchange} />
						{#if problem.incident}
							{const number = $derived(problem.incident)}
							<p class="handled">
								<span class="phase incident">Incident {number}</span>
								{incidents.find((i) => i.number === number)?.title ?? ''}
								<button class="link" onclick={() => (ui.incident = number)}>Show it</button>
							</p>
						{:else}
							<form class="ack-form" onsubmit={(e) => toIncident(e, problem.id)}>
								<input
									bind:value={incidentTitle}
									required
									maxlength="120"
									placeholder="What to call the incident"
									aria-label="Incident title"
								/>
								<input
									bind:value={ui.person}
									required
									maxlength="64"
									placeholder="Your name"
									aria-label="Opened by"
									autocomplete="name"
								/>
								<button type="submit" class="t-primary">Open incident</button>
							</form>
							{#each openIncidents.slice(0, 3) as i (i.number)}
								<p class="muted">
									<button class="link" onclick={() => toIncident(null, problem.id, i.number)}>
										Add to incident {i.number}
									</button>: {i.title}
								</p>
							{/each}
						{/if}
						{#if incidentProblem}<p class="notice t-message t-error" role="alert">
								{incidentProblem}
							</p>{/if}
					{:else if problem.ack}
						<p class="handled">
							<span class="phase ack">On it</span>
							{problem.ack.by} since {clock(problem.ack.at)}
						</p>
					{/if}
					{#if live}
						<div class="now" role="group" aria-label="State now">
							{@render stateNow(problem.target)}
							{#if answering}<p>{answering}</p>{/if}
						</div>
					{/if}
					<Routing {index} {problem} {oncall} {onchange} />
					{#if comparison && problem.target.kind === 'links'}
						{const ids = $derived(problem.target.ids)}
						{#each comparison.findings.filter((f) => f.link && ids.includes(f.link)) as f (f.id)}
							<p class="handled">
								<span class="phase drift">Discovery</span>
								{named(f.title)}: {named(f.detail)}
								<button class="link" onclick={() => showDiscovery(null)}>Show on the map</button>
							</p>
						{/each}
					{/if}
				{/if}
				{#if !ui.whatIf.length && problem?.networks.length}
					{@render acrossNetworks(problem.networks, true)}
				{/if}
				{#if impact}{@render consequences(impact)}{/if}
				{#if ui.whatIf.length && whatIfNetworks.length}
					{@render acrossNetworks(whatIfNetworks, false)}
				{/if}
				{#if ui.whatIf.length && whatIfResources.length}
					{@render acrossResources(whatIfResources)}
				{/if}
			</section>
		{/if}

		{#if selection}
			<section aria-label="Selection">
				<button class="close" onclick={() => select(null)} aria-label="Close details">×</button>

				{#if selection.kind === 'device'}
					{const device = $derived(index.devices.get(selection.id))}
					{#if device}
						{const neighbors = $derived(neighborsOf(index, device.name))}
						{const of = $derived(target('device', device.name))}
						<h2>{shown(device.name)}</h2>
						{@render overridden(of)}
						<p>
							<span class="role" style:--role={ROLE_COLOR[device.role]}>
								{ROLE_LABEL[device.role]}
							</span>
							at {@render siteLink(device.site)}
							{index.sites.get(device.site)?.name}
							{@render locked(of, 'role', 'Role')}
							{@render locked(of, 'site', 'Site')}
						</p>
						{#if !problemsOwn}{@render deviceNow(device.name)}{/if}
						<dl>
							{#if device.hostname}<dt>Hostname</dt>
								<dd class="mono">{device.hostname}</dd>{/if}
							{#if device.fqdn}<dt>FQDN</dt>
								<dd class="mono">{device.fqdn}</dd>{/if}
							{#if device.model_name}<dt>Model</dt>
								<dd>{device.model_name} {@render locked(of, 'model_name')}</dd>{/if}
							{#if device.pid}<dt>PID</dt>
								<dd>{device.pid} {@render locked(of, 'pid')}</dd>{/if}
							{#if device.platform}<dt>Platform</dt>
								<dd>{device.platform} {@render locked(of, 'platform')}</dd>{/if}
							{#if device.mgmt_ip}<dt>Management</dt>
								<dd>
									<span class="mono">{device.mgmt_ip}</span>
									{@render locked(of, 'mgmt_ip')}
								</dd>{/if}
							{#if device.location}<dt>Location</dt>
								<dd>{device.location} {@render locked(of, 'location')}</dd>{/if}
							{#if local}<LocalTime zone={local.zone} />{/if}
							{#if device.priority}<dt>Priority</dt>
								<dd>
									{#if deviceHidden(index, device.name)}
										Ignored <span class="muted">· hidden from status here</span>
									{:else}
										{PRIORITY_LABEL[device.priority]}
										<span class="muted">
											· for its cables and circuits without their own{device.priority === 'high'
												? ', and its own problems first'
												: ''}
										</span>
									{/if}
									{@render locked(of, 'priority')}
								</dd>{/if}
						</dl>
						{@render facts(of)}
						<p class="actions">
							<button onclick={() => showNeighborhood({ kind: 'device', id: device.name })}>
								Show neighborhood
							</button>
							<button onclick={() => startPath(device.name)}>Path from here</button>
							{@render whatIf(selection, 'What if it fails?')}
							{@render planButton(selection)}
						</p>
						<OnCallFor {index} {oncall} {ownership} item={selection} />
						<MaintenanceFor {index} {windows} item={selection} />
						<DiscoveryFor {index} {comparison} {changes} item={selection} />
						<OverridesFor {of} {index} />
						<h3>Neighbors ({neighbors.length})</h3>
						<table>
							<thead>
								<tr>
									<th>Local</th><th>Neighbor</th><th>Remote</th><th>Speed</th>
									{#if live}<th title="Percent of capacity, out of and into this device">
											Out / in
										</th>{/if}
									{#if history?.device === device.name}<th
											title="Load in the busier direction over the last 24 hours: amber from 80%, red from 95%; red ticks where the link was down"
										>
											24 h
										</th>{/if}
								</tr>
							</thead>
							<tbody>
								{#each neighbors as n (n.link.id)}
									<tr onclick={() => select({ kind: 'links', ids: [n.link.id] }, true)}>
										<td class="mono">
											{shortInterface(n.local.interface)}
											{#if n.local.lag}<span class="tag">{shortInterface(n.local.lag)}</span>{/if}
										</td>
										{#if isDeviceEnd(n.remote)}
											<td>{@render deviceLink(n.remote.device)}</td>
											<td class="mono">{shortInterface(n.remote.interface)}</td>
										{:else}
											<td>{@render beyondLink(n.remote, index)}</td>
											<td class="mono">
												{'external' in n.remote ? (n.remote.interface ?? '') : ''}
											</td>
										{/if}
										<td>
											{formatSpeed(n.link.speed_mbps)}
											{#if n.link.kind === 'wan'}<span class="tag wan">WAN</span>{/if}
										</td>
										{#if live}
											{const at = $derived(loadAt(live, n.link, n.local))}
											<td class="nowrap">{@render load(at.health, at.out, at.in)}</td>
										{/if}
										{#if history?.device === device.name}
											{const h = $derived(
												history.interfaces.find((i) => i.interface === n.local.interface)
											)}
											<td>
												{#if h}<Spark
														values={busier(h)}
														down={h.oper.map((o) => o === 'down')}
														start={Date.parse(history.start)}
														step={history.step_s * 1000}
														at={replayed}
													/>{/if}
											</td>
										{/if}
									</tr>
								{/each}
							</tbody>
						</table>
					{/if}
				{:else if selection.kind === 'site'}
					{const site = $derived(index.sites.get(selection.id))}
					{#if site}
						{#key site.code}
							<SiteDetails
								bind:this={siteDetails}
								{index}
								{site}
								now={problemsOwn ? null : stateNow}
								{live}
								{status}
								span={problemSpan}
								{oncall}
								{ownership}
								{windows}
								{comparison}
								{changes}
							/>
						{/key}
					{/if}
				{:else}
					<LinkDetails
						{index}
						item={selection}
						now={problemsOwn ? null : stateNow}
						{live}
						{oncall}
						{ownership}
						{windows}
						{comparison}
						{changes}
					/>
				{/if}
			</section>
		{/if}
		{#if layer}
			<section aria-label="Selection">
				<button class="close" onclick={() => select(null)} aria-label="Close details">×</button>
				<LayerDetails {index} selection={layer} {live} {status} {risks} {comparison} />
			</section>
		{/if}
	</aside>
{/if}

<style>
	.details {
		position: relative;
		flex: none;
		width: min(420px, 45vw);
		overflow-y: auto;
		background: var(--surface);
		border-left: 1px solid var(--border);
		padding: 14px 16px;
		font-size: 13px;
	}
	section {
		position: relative;
	}
	.path {
		margin: -14px -16px 14px;
		padding: 14px 16px;
		border-bottom: 1px solid var(--border);
		background: color-mix(in srgb, var(--path) 8%, var(--surface));
	}
	.impact {
		margin: -14px -16px 14px;
		padding: 14px 16px;
		border-bottom: 1px solid var(--border);
		background: var(--fill-error);
	}
	/* On the panel's own ground, which the chart's colors are checked on. */
	.now {
		margin: 8px 0;
		padding: 6px 8px;
		border: 1px solid var(--border);
		border-radius: var(--radius-small);
		background: var(--surface);
	}
	.now h3 {
		margin-top: 8px;
	}
	.phase {
		display: inline-block;
		margin-right: 6px;
		padding: 0 6px;
		border-radius: var(--radius-pill);
		border: 1px solid var(--border);
		font-size: 11px;
		color: var(--ink-muted);
	}
	.phase.open {
		border-color: var(--series-in);
		color: var(--ink);
	}
	.phase.drift {
		border-color: var(--series-4);
		color: var(--ink);
	}
	.phase.ack {
		border-color: var(--edge-attention);
		color: var(--ink);
	}
	.phase.incident {
		border-color: var(--edge-error);
		color: var(--ink);
	}
	.handled {
		margin: 6px 0;
	}
	.ack-form {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin: 8px 0 4px;
	}
	.ack-form input {
		flex: 1 1 120px;
		padding: 3px 6px;
	}
	.failures,
	.groups {
		margin: 6px 0;
		padding-left: 18px;
	}
	.failures li,
	.groups li {
		margin: 3px 0;
	}
	.remove {
		border: none;
		background: none;
		padding: 0 4px;
		color: var(--ink-muted);
	}
	.names {
		display: flex;
		flex-wrap: wrap;
		gap: 2px 12px;
	}
	.hops {
		margin: 6px 0;
		padding-left: 22px;
	}
	.hops li {
		margin: 3px 0;
	}
	.hops .mono {
		color: var(--ink-muted);
		margin-left: 6px;
	}
	.close {
		position: absolute;
		top: 8px;
		right: 8px;
		border: none;
		background: none;
		font-size: 20px;
		color: var(--ink-muted);
		cursor: pointer;
	}
	h2 {
		margin: 0 24px 6px 0;
		font-size: 17px;
		word-break: break-all;
	}
	h3 {
		margin: 16px 0 6px;
		font-size: 13px;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	p {
		margin: 4px 0;
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 2px 12px;
		margin: 8px 0;
	}
	dt {
		color: var(--ink-muted);
	}
	dd {
		margin: 0;
	}
	table {
		width: 100%;
		border-collapse: collapse;
	}
	th {
		text-align: left;
		padding: 3px 4px;
	}
	td {
		padding: 3px 4px;
		vertical-align: top;
	}
	tbody tr:hover {
		cursor: pointer;
	}
	.mono {
		font-family: var(--font-mono);
		font-size: 12px;
	}
	.muted {
		color: var(--ink-muted);
	}
	.tag {
		font-size: 10px;
		padding: 0 4px;
		border-radius: var(--radius-small);
		background: var(--surface-alt);
		border: 1px solid var(--border);
		color: var(--ink-muted);
		margin-left: 4px;
	}
	.tag.wan {
		color: var(--wan);
		border-color: var(--wan);
	}
	.role {
		display: inline-block;
		padding: 1px 6px;
		border-radius: var(--radius-pill);
		border: 1px solid var(--role);
		color: var(--role);
		font-size: 12px;
		margin-right: 4px;
	}
	.nowrap {
		white-space: nowrap;
	}
	.reach {
		margin: 6px 0 10px;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin: 10px 0;
	}
	.actions button {
		white-space: nowrap;
	}
	.dot {
		display: inline-block;
		width: 8px;
		height: 8px;
		border-radius: 2px;
		background: var(--role);
		margin-right: 6px;
	}
	.dot.depth {
		border-radius: 50%;
		background: var(--depth);
	}
	details {
		margin-top: 14px;
	}
	summary {
		cursor: pointer;
		color: var(--ink-muted);
	}
</style>
