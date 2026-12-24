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
	import { lineDetail, networkLine, resourceLine, type ResourceImpact } from './across.ts';
	import type { NetworkImpact, Problem, ProblemSpan } from './api/analysis.ts';
	import type { RiskReport } from './api/risks.ts';
	import type { Change } from './api/changes.ts';
	import type { Comparison } from './api/discovery.ts';
	import type { OnCall, Ownership } from './api/oncall.ts';
	import { acknowledge, unacknowledge, type Window } from './api/operations.ts';
	import { joinIncident, openIncident, type IncidentSummary } from './api/incidents.ts';
	import { fetchHistory, type DeviceHistory, type InterfaceHistory } from './api/state.ts';
	import type { Endpoint, FarEnd, Link } from './api/topology.ts';
	import type { StatusReport } from './api/status.ts';
	import { linkHistory } from './history.ts';
	import { phaseOf, span, windowsFor } from './maintenance.ts';
	import type { Impact } from './impact.ts';
	import {
		deviceHealth,
		groupHealth,
		HEALTH_LABEL,
		linkLive,
		type DeviceHealth,
		type LiveIndex
	} from './live.ts';
	import { linksBetween, type PathResult } from './paths.ts';
	import {
		addFailure,
		planMaintenance,
		rememberName,
		clearPath,
		expandedSites,
		select,
		showDiscovery,
		showNeighborhood,
		startPath,
		topo,
		ui,
		isPhysical,
		type AnySelection,
		type Failure,
		type Selection
	} from './state.svelte.ts';
	import LayerDetails from './LayerDetails.svelte';
	import { siteStatus, statusInk, statusOf } from './status.ts';
	import { layersOf } from './layers.ts';
	import { term } from './terms.ts';
	import DiscoveryFor from './DiscoveryFor.svelte';
	import ConnectionFacts from './ConnectionFacts.svelte';
	import { carriersOf, circuitsOf, idsOf, lagMembers, lagOf } from './connections.ts';
	import { linkRating, PRIORITY_LABEL, ratingText } from './priorities.ts';
	import OnCallFor from './OnCallFor.svelte';
	import OverridesFor, {
		deviceHidden,
		facts,
		linkHidden,
		locked,
		overridden
	} from './OverridesFor.svelte';
	import { named, shown, target, targetOf } from './overrides.svelte.ts';
	import PageButton from './PageButton.svelte';
	import { answers } from './problem-kinds.ts';
	import Routing from './Routing.svelte';
	import { sinceWhen } from './since.ts';
	import SitePosition from './SitePosition.svelte';
	import Spark from './Spark.svelte';
	import {
		COLOR,
		depthColor,
		HEALTH_COLOR,
		HEALTH_GLYPH,
		ROLE_COLOR,
		SERIES_COLOR,
		utilColor
	} from './theme.svelte.ts';
	import TimeChart from './TimeChart.svelte';
	import { clock, zoneLabel, zoneName } from './time.svelte.ts';
	import {
		cidOf,
		compareNatural,
		deviceEnds,
		endLetters,
		endName,
		isDeviceEnd,
		formatSpeed,
		linkEnds,
		linkName,
		neighborsOf,
		plural,
		ROLE_LABEL,
		ROLES,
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

	const HEALTHS: DeviceHealth[] = ['down', 'degraded', 'nodata', 'up', 'unmonitored'];
	const LINK_STATE: Record<string, string> = {
		down: 'down',
		nodata: 'no data',
		unmonitored: 'not monitored'
	};
	/** Most groups of exposed devices a "what if" lists one by one. */
	const MAX_GROUPS = 8;
	/** Most rows of each of a problem's lists before it is asked for all of them. */
	const FOLD = 5;
	/** The lists of a problem shown whole, by the problem's id and the list's name. */
	let whole = $state<Record<string, boolean>>({});

	let ackNote = $state('');
	let ackProblem = $state<string | null>(null);
	/** What to call an incident opened from the problem shown: its title, unless changed. */
	let incidentTitle = $derived(named(problem?.title ?? ''));
	let incidentProblem = $state<string | null>(null);
	const openIncidents = $derived(incidents.filter((i) => i.status !== 'closed'));
	const RECENT_MS = 24 * 60 * 60_000;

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

	/** Load on a link as seen leaving and entering one of its ends. */
	function loadAt(l: LiveIndex, link: Link, end: Endpoint) {
		const state = linkLive(l, link);
		const fromA = link.a.device === end.device && link.a.interface === end.interface;
		return {
			health: state.health,
			out: fromA ? state.aToB : state.bToA,
			in: fromA ? state.bToA : state.aToB
		};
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

	/** That a device of an outage answers all the same, which the core reaches over no documented path. */
	const answering = $derived(live && problem ? answers(live, problem) : null);

	// The zone of the site selected, or of the device's site, for its local time.
	const local = $derived(siteZone(index, selection));
	let localNow = $state(Date.now());

	// Local time is to the minute, so it moves on at each minute.
	$effect(() => {
		if (!local) return;
		let timer: ReturnType<typeof setTimeout>;
		const tick = () => {
			const ms = Date.now();
			localNow = ms;
			timer = setTimeout(tick, 60_000 - (ms % 60_000));
		};
		tick();
		return () => clearTimeout(timer);
	});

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

	/** Select a name in the panel; the click must not also reach its row, which selects the link. */
	function follow(e: MouseEvent, target: AnySelection): void {
		e.stopPropagation();
		select(target, true);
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

	function siteWanLinks(code: string): { local: Endpoint; remote: FarEnd; link: Link }[] {
		return (index.devicesBySite.get(code) ?? []).flatMap((d) =>
			neighborsOf(index, d.name).filter(
				(n) => !isDeviceEnd(n.remote) || siteOf(index, n.remote.device) !== code
			)
		);
	}
</script>

{#snippet healthBadge(health: DeviceHealth, text: string)}
	<span class={['health', { hollow: health === 'unmonitored' }]} style:--c={HEALTH_COLOR[health]}>
		<i>{HEALTH_GLYPH[health]}</i>{text}
	</span>
{/snippet}

{#snippet load(health: string, out: number | null, inbound: number | null)}
	{#if health === 'ok' && out !== null && inbound !== null}
		<i class="bar" style:background={utilColor(Math.max(out, inbound))}></i>{Math.round(out)}% / {Math.round(
			inbound
		)}%
	{:else}
		<span class="muted">{LINK_STATE[health] ?? '—'}</span>
	{/if}
{/snippet}

{#snippet deviceLink(name: string)}
	<button class="link" onclick={(e) => follow(e, { kind: 'device', id: name })}>
		{shown(name)}
	</button>
{/snippet}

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

{#snippet siteNow(code: string)}
	{#if live}
		{const { counts } = $derived(
			groupHealth(
				live,
				(index.devicesBySite.get(code) ?? []).map((d) => d.name)
			)
		)}
		<p class="roles">
			{#each HEALTHS as health (health)}
				{#if counts[health]}
					{@render healthBadge(health, `${counts[health]} ${HEALTH_LABEL[health]}`)}
				{/if}
			{/each}
		</p>
	{/if}
{/snippet}

{#snippet linkDay(link: Link)}
	{const ends = $derived(endLetters([link]))}
	{const own = $derived(deviceEnds(link).some((e) => e.device === historyDevice))}
	{#if history}
		{const series = $derived(linkHistory(history, link))}
		{#if series}
			<h3>Last 24 hours</h3>
			<TimeChart
				label="Load on the link over the last 24 hours, as seen from {shown(history.device)}"
				start={Date.parse(history.start)}
				step={history.step_s * 1000}
				series={[
					{ label: `${ends.a}→${ends.b}`, color: SERIES_COLOR[0], values: series.aToB },
					{ label: `${ends.b}→${ends.a}`, color: SERIES_COLOR[1], values: series.bToA }
				]}
				unit="%"
				max={100}
				levels={[80, 95]}
				strip={series.down.map((d) => (d ? DOWN : null))}
				at={replayed}
				onpick={replay}
			/>
		{/if}
	{:else if historyProblem && own}
		<p class="muted">History unavailable: {historyProblem}</p>
	{/if}
{/snippet}

{#snippet linkNow(link: Link)}
	{#if live}
		{const ends = $derived(endLetters([link]))}
		{const at = $derived(loadAt(live, link, link.a))}
		<p>
			{#if at.health === 'down'}
				{@render healthBadge('down', 'Down')}
			{:else}
				Load {ends.a}→{ends.b} / {ends.b}→{ends.a}: {@render load(at.health, at.out, at.in)}
			{/if}
		</p>
		{@render linkDay(link)}
	{/if}
{/snippet}

{#snippet stateNow(item: Selection)}
	{#if item.kind === 'device'}
		{@render deviceNow(item.id)}
	{:else if item.kind === 'site'}
		{@render siteNow(item.id)}
	{:else}
		{#each item.ids.flatMap((id) => index.links.get(id) ?? []) as link (link.id)}
			{@render linkNow(link)}
		{/each}
	{/if}
{/snippet}

{#snippet showAll(count: number, list: string)}
	{const key = $derived(`${problem?.id} ${list}`)}
	{#if count > FOLD}
		<p>
			<button
				class="link"
				aria-expanded={whole[key] ?? false}
				onclick={() => (whole[key] = !whole[key])}
			>
				{whole[key] ? `Show the first ${FOLD}` : `Show all ${count}`}
			</button>
		</p>
	{/if}
{/snippet}

{#snippet localTime(zone: string)}
	<dt>Local time</dt>
	<dd>
		{clock(new Date(localNow), zone)}
		{zoneName(new Date(localNow), zone)} <span class="muted">· {zoneLabel(zone)}</span>
	</dd>
{/snippet}

{#snippet siteLink(code: string)}
	<button class="link" onclick={(e) => follow(e, { kind: 'site', id: code })}>{code}</button>
{/snippet}

{#snippet whatIf(item: Failure, label: string, adding = 'Add to what if')}
	{const added = $derived(ui.whatIf.some((f) => JSON.stringify(f) === JSON.stringify(item)))}
	<button disabled={added} onclick={() => addFailure($state.snapshot(item))}>
		{added ? 'In what if' : ui.whatIf.length ? adding : label}
	</button>
{/snippet}

{#snippet siteNetworks(code: string)}
	{const { networksAt, slices } = $derived(layersOf(index))}
	{const names = $derived(networksAt.get(code) ?? [])}
	{#if names.length}
		<h3>Networks ({names.length + (status ? 1 : 0)})</h3>
		<table class="site-networks">
			<tbody>
				{#if status}
					{const here = $derived(siteStatus(status.whole, code))}
					<tr>
						<td class="nowrap">{status.whole.name}</td>
						<td class="nowrap" style:color={statusInk(here.status)}>{here.word}</td>
						<td class="muted">{named(here.reason)}</td>
					</tr>
				{/if}
				{#each names as name (name)}
					{const now = $derived(statusOf(status, name))}
					{const here = $derived(now ? siteStatus(now, code) : null)}
					<tr onclick={() => select({ kind: 'network', id: name }, true)}>
						<td class="nowrap">
							<span class="dot depth" style:--depth={depthColor(slices.get(name)?.depth ?? 0)}
							></span>{name}
						</td>
						{#if here}
							<td class="nowrap" style:color={statusInk(here.status)}>{here.word}</td>
							<td class="muted">{named(here.reason)}</td>
						{/if}
					</tr>
				{/each}
			</tbody>
		</table>
	{/if}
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

{#snippet planButton(item: Selection)}
	<button onclick={() => planMaintenance([$state.snapshot(item)])}>Plan maintenance…</button>
{/snippet}

{#snippet maintenanceOf(item: Selection)}
	{const now = $derived(Date.now())}
	{const found = $derived(
		windowsFor(index, windows, item).filter(
			(w) => phaseOf(w, now) !== 'ended' || now - Date.parse(w.end) < RECENT_MS
		)
	)}
	{#if found.length}
		<h3>Maintenance ({found.length})</h3>
		<ul class="windows">
			{#each found as w (w.id)}
				{const phase = $derived(phaseOf(w, now))}
				<li>
					<span class="phase {phase}">
						{phase === 'open' ? 'Open now' : phase === 'upcoming' ? 'Coming up' : 'Ended'}
					</span>
					{w.title} <span class="muted">· {span(w)} · {w.by}</span>
				</li>
			{/each}
		</ul>
	{/if}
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

{#snippet endpoint(end: FarEnd)}
	{#if isDeviceEnd(end)}
		{@render deviceLink(end.device)}
		<span class="mono">{shortInterface(end.interface)}</span>
		{#if end.lag}<span class="tag">{shortInterface(end.lag)}</span>{/if}
	{:else}
		{@render beyondLink(end)}
		{#if 'external' in end && end.interface}<span class="mono">{end.interface}</span>{/if}
	{/if}
{/snippet}

{#snippet beyondLink(end: FarEnd)}
	{const target: AnySelection = $derived(
		'transport' in end
			? { kind: 'transport', id: end.transport }
			: { kind: 'external', id: endName(end) }
	)}
	<button class="link" onclick={(e) => follow(e, target)}>
		{'transport' in end ? end.transport : shown(endName(end))}
	</button>
	<span class="tag outside">
		{'transport' in end ? term(index, 'transport') : term(index, 'external')}
	</span>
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
							{#if local}{@render localTime(local.zone)}{/if}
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
						{@render maintenanceOf(selection)}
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
											<td>{@render beyondLink(n.remote)}</td>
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
						{const devices = $derived(index.devicesBySite.get(site.code) ?? [])}
						{const wan = $derived(siteWanLinks(site.code))}
						{const of = $derived(target('site', site.code))}
						<h2>{site.code} · {site.name}</h2>
						{@render overridden(of)}
						<SitePosition {site} />
						{#if local}<dl>{@render localTime(local.zone)}</dl>{/if}
						{@render facts(of)}
						<p class="roles">
							{#each ROLES as role (role)}
								{const count = $derived(devices.filter((d) => d.role === role).length)}
								{#if count}
									<span class="role" style:--role={ROLE_COLOR[role]}>
										{count}
										{ROLE_LABEL[role]}
									</span>
								{/if}
							{/each}
						</p>
						{#if !problemsOwn}{@render siteNow(site.code)}{/if}
						<p class="actions">
							<button
								title="Show the site's devices in the hierarchy and topology views"
								onclick={() =>
									expandedSites.has(site.code)
										? expandedSites.delete(site.code)
										: expandedSites.add(site.code)}
							>
								{expandedSites.has(site.code) ? 'Collapse site' : 'Expand site'}
							</button>
							<button onclick={() => showNeighborhood({ kind: 'site', id: site.code })}>
								Show neighborhood
							</button>
							{@render whatIf(selection, 'What if it fails?')}
							{@render planButton(selection)}
						</p>
						<OnCallFor {index} {oncall} {ownership} item={selection} />
						{@render maintenanceOf(selection)}
						<DiscoveryFor {index} {comparison} {changes} item={selection} />
						<OverridesFor {of} {index} />
						{@render siteNetworks(site.code)}
						<h3>Links to other sites ({wan.length})</h3>
						<table>
							<thead><tr><th>Local</th><th>Remote</th><th>Speed</th><th>Circuit</th></tr></thead>
							<tbody>
								{#each wan as n (n.link.id)}
									<tr onclick={() => select({ kind: 'links', ids: [n.link.id] }, true)}>
										<td>{@render endpoint(n.local)}</td>
										<td>
											{#if isDeviceEnd(n.remote)}{@render siteLink(
													siteOf(index, n.remote.device)
												)}{/if}
											{@render endpoint(n.remote)}
										</td>
										<td>{formatSpeed(n.link.speed_mbps)}</td>
										<td class="muted">
											{n.link.circuit ? `${n.link.circuit.carrier} ${cidOf(n.link) ?? ''}` : ''}
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
						<details>
							<summary>Devices ({devices.length})</summary>
							<ul class="devices">
								{#each devices as d (d.name)}
									<li>
										<span class="dot" style:--role={ROLE_COLOR[d.role]}></span>{@render deviceLink(
											d.name
										)}
									</li>
								{/each}
							</ul>
						</details>
					{/if}
				{:else}
					{const links = $derived(selection.ids.flatMap((id) => index.links.get(id) ?? []))}
					{const ends = $derived(endLetters(links))}
					{const total = $derived(links.reduce((s, l) => s + l.speed_mbps, 0))}
					{const of = $derived(targetOf(selection))}
					{const only = $derived(links.length === 1 ? links[0] : undefined)}
					{#if only}<p class="kind">Link</p>{/if}
					<h2>{only ? named(linkEnds(only)) : `${links.length} links`}</h2>
					{#if of}{@render overridden(of)}{/if}
					<p class="muted">
						{formatSpeed(total)} total capacity
						{#if of}
							{@render locked(of, 'speed_mbps', 'Speed')}
							{@render locked(of, 'kind', 'Kind')}
						{/if}
					</p>
					{#if of}{@render facts(of)}{/if}
					{const carriers = $derived(links.length === 1 ? carriersOf(links[0]?.circuit) : [])}
					<p class="actions">
						{@render whatIf(
							selection,
							links.length === 1 ? 'What if it fails?' : 'What if they fail?'
						)}
						{#each carriers as carrier (carrier)}
							{@render whatIf(
								{ kind: 'carrier', id: carrier },
								`What if ${carrier} fails?`,
								`Add ${carrier} to what if`
							)}
						{/each}
						{@render planButton(selection)}
					</p>
					<OnCallFor {index} {oncall} {ownership} item={selection} />
					{@render maintenanceOf(selection)}
					<DiscoveryFor {index} {comparison} {changes} item={selection} />
					{#if of}<OverridesFor {of} {index} />{/if}
					<table>
						<thead>
							<tr>
								<th>{ends.a} {ends.word}</th><th>{ends.b} {ends.word}</th><th>Speed</th>
								{#if live}<th
										title="Percent of capacity, {ends.a} to {ends.b} and {ends.b} to {ends.a}"
									>
										{ends.a}→{ends.b} / {ends.b}→{ends.a}
									</th>{/if}
							</tr>
						</thead>
						<tbody>
							{#each links as link (link.id)}
								<tr>
									<td>{@render endpoint(link.a)}</td>
									<td>{@render endpoint(link.b)}</td>
									<td>
										{formatSpeed(link.speed_mbps)}
										{#if link.kind === 'wan'}<span class="tag wan">WAN</span>{/if}
									</td>
									{#if live}
										{const at = $derived(loadAt(live, link, link.a))}
										<td class="nowrap">{@render load(at.health, at.out, at.in)}</td>
									{/if}
								</tr>
								{#if link.circuit && links.length > 1}
									<tr class="sub">
										<td colspan={live ? 4 : 3}>
											{named(linkName(link))} · {link.circuit.carrier}
										</td>
									</tr>
								{/if}
							{/each}
						</tbody>
					</table>
					{const channel = $derived(links[0] ? lagOf(index.topology, links[0]) : null)}
					{const members = $derived(channel ? lagMembers(index.topology, channel) : [])}
					{#if channel && links.length > 1 && members.every((m) => selection.ids.includes(m.id))}
						{const lag = $derived(target('lag', channel.id))}
						<h3>Port channel</h3>
						{@render overridden(lag)}
						<dl>
							<dt>Channel</dt>
							<dd>
								{shown(channel.a.device)}
								{shortInterface(channel.a.interface)} – {shown(channel.b.device)}
								{shortInterface(channel.b.interface)}
							</dd>
							{#each idsOf(channel) as id (id.label)}<dt>{id.label}</dt>
								<dd>
									<span class="mono">{id.value}</span>
									{#if id.field}{@render locked(lag, id.field)}{/if}
								</dd>{/each}
						</dl>
						<table class="members">
							<thead>
								<tr><th>Member</th><th>CID</th><th>Carrier CID</th><th>Priority</th></tr>
							</thead>
							<tbody>
								{#each members as m (m.id)}
									{const rating = $derived(linkRating(index.topology, m))}
									<tr onclick={() => select({ kind: 'links', ids: [m.id] }, true)}>
										<td class="mono">{shortInterface(m.a.interface)}</td>
										<td class="mono">{m.circuit?.enterprise_circuit_id ?? m.cable_id ?? ''}</td>
										<td class="mono">{m.circuit?.carrier_circuit_id ?? ''}</td>
										<td
											title={linkHidden(index, m)
												? 'Ignored · hidden from status here'
												: named(ratingText(rating))}
										>
											{PRIORITY_LABEL[rating.priority]}
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
						{@render facts(lag)}
						<OverridesFor of={lag} {index} />
					{/if}
					{#if links.length === 1 && links[0]}
						<ConnectionFacts {index} item={{ kind: 'link', link: links[0] }} />
					{/if}
					{#if only && !problemsOwn}{@render linkDay(only)}{/if}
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
	.windows {
		margin: 4px 0;
		padding: 0;
		list-style: none;
	}
	.windows li {
		margin: 3px 0;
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
	.kind {
		color: var(--ink-muted);
		font-size: 12px;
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
	tr.sub td {
		color: var(--ink-muted);
		font-size: 12px;
		padding-top: 0;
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
	.tag.outside {
		border-style: dashed;
		border-color: var(--edge-neutral);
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
	.roles {
		margin: 8px 0;
	}
	.health {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		margin-right: 10px;
	}
	.health i {
		display: inline-grid;
		place-items: center;
		width: 14px;
		height: 14px;
		border-radius: 50%;
		background: var(--c);
		color: var(--page);
		font-style: normal;
		font-size: 11px;
		font-weight: 700;
	}
	.health.hollow i {
		box-sizing: border-box;
		background: none;
		border: 1px solid var(--c);
	}
	.bar {
		display: inline-block;
		width: 8px;
		height: 8px;
		border-radius: 2px;
		margin-right: 5px;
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
	.devices {
		columns: 2;
		list-style: none;
		padding: 0;
		margin: 6px 0;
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
