<!--
@component
Details of a site, in the order a person works through one in trouble: its
name and place; how it is now, with the names of what is not as it should
be; whom to call; its circuits, each on a row with its state and load; its
links to other sites; and its devices, worst first. At a site with many
devices, those in trouble, then a line for each role that opens. Then parts
that open: its networks, tags and labels, maintenance, discovery, and
overrides. Without live state, what the topology says of the same things.
-->
<script module lang="ts">
	import type { Device, Endpoint, FarEnd, Link } from './api/topology.ts';
	import {
		byWorst,
		deviceHealth,
		linkLive,
		linkSays,
		type DeviceHealth,
		type LiveIndex
	} from './live.ts';
	import {
		compareNatural,
		isDeviceEnd,
		neighborsOf,
		ROLES,
		siteOf,
		type TopologyIndex
	} from './topology.ts';

	/** At a site with more devices, those with nothing wrong are one line for each role. */
	export const MANY_DEVICES = 30;

	/** A link that leaves a site, from its end there. */
	export interface WayOut {
		local: Endpoint;
		remote: FarEnd;
		link: Link;
	}

	/**
	 * Every link from a site to another site, a transport, or an external node.
	 *
	 * @param index - Topology index.
	 * @param code - The site's code.
	 * @returns The links, by the site's devices and their ports.
	 */
	export function waysOut(index: TopologyIndex, code: string): WayOut[] {
		return (index.devicesBySite.get(code) ?? []).flatMap((d) =>
			neighborsOf(index, d.name).filter(
				(n) => !isDeviceEnd(n.remote) || siteOf(index, n.remote.device) !== code
			)
		);
	}

	/**
	 * A site's circuits for a person who looks for the bad one: down first,
	 * then the fullest.
	 *
	 * @param ways - Its links to elsewhere.
	 * @param live - Live index.
	 * @returns Those that are circuits.
	 */
	export function circuitsWorstFirst(ways: WayOut[], live: LiveIndex): WayOut[] {
		return ways
			.filter((w) => w.link.circuit)
			.map((way) => ({ way, state: linkLive(live, way.link) }))
			.sort(
				(x, y) =>
					Number(y.state.health === 'down') - Number(x.state.health === 'down') ||
					byWorst(linkSays(x.state).health, linkSays(y.state).health) ||
					(y.state.utilPct ?? 0) - (x.state.utilPct ?? 0)
			)
			.map(({ way }) => way);
	}

	/** A site's devices as the details list them. */
	export interface DeviceList {
		/** One by one, worst first. */
		listed: { device: Device; health: DeviceHealth | null }[];
		/** With nothing wrong, by role, at a site with many. */
		roles: { role: Device['role']; devices: Device[] }[];
	}

	/**
	 * A site's devices, worst first, by name. At a site with many, only those
	 * in trouble are listed one by one, and the rest are grouped by role.
	 *
	 * @param devices - The site's devices.
	 * @param live - Live index, or null without live state.
	 * @returns Those to list, and the roles.
	 */
	export function listDevices(devices: Device[], live: LiveIndex | null): DeviceList {
		const all = devices
			.map((device) => ({ device, health: live ? deviceHealth(live, device.name) : null }))
			.sort(
				(x, y) =>
					byWorst(x.health ?? 'up', y.health ?? 'up') ||
					compareNatural(x.device.name, y.device.name)
			);
		if (devices.length <= MANY_DEVICES) return { listed: all, roles: [] };
		const fine = all.filter((d) => !d.health || d.health === 'up' || d.health === 'unmonitored');
		return {
			listed: all.filter((d) => !fine.includes(d)),
			roles: ROLES.map((role) => ({
				role,
				devices: fine.map((d) => d.device).filter((d) => d.role === role)
			})).filter((r) => r.devices.length > 0)
		};
	}
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { ProblemSpan } from './api/analysis.ts';
	import type { Change } from './api/changes.ts';
	import type { Comparison } from './api/discovery.ts';
	import type { OnCall, Ownership } from './api/oncall.ts';
	import type { Window } from './api/operations.ts';
	import type { StatusReport } from './api/status.ts';
	import type { Site } from './api/topology.ts';
	import {
		beyondLink,
		deviceLink,
		healthMark,
		load,
		loadAt,
		planButton,
		siteLink,
		whatIf
	} from './DetailParts.svelte';
	import DiscoveryFor from './DiscoveryFor.svelte';
	import { layersOf } from './layers.ts';
	import { groupHealth, HEALTH_LABEL } from './live.ts';
	import LocalTime from './LocalTime.svelte';
	import MaintenanceFor from './MaintenanceFor.svelte';
	import OnCallFor from './OnCallFor.svelte';
	import OverridesFor, { factCount, facts, overridden } from './OverridesFor.svelte';
	import { named, target } from './overrides.svelte.ts';
	import Part from './Part.svelte';
	import ShowAll, { FOLD } from './ShowAll.svelte';
	import { wrongSince } from './since.ts';
	import SitePosition from './SitePosition.svelte';
	import { expandedSites, select, showNeighborhood, type Selection } from './state.svelte.ts';
	import { siteStatus, statusCounts, statusInk, statusOf } from './status.ts';
	import { depthColor, ROLE_COLOR } from './theme.svelte.ts';
	import {
		cidOf,
		formatSpeed,
		linkEnds,
		linkName,
		ROLE_LABEL,
		shortInterface
	} from './topology.ts';
	import { siteZone } from './zones.ts';

	const {
		index,
		site,
		now = null,
		live,
		status,
		span,
		oncall,
		ownership,
		windows,
		comparison,
		changes
	}: {
		index: TopologyIndex;
		site: Site;
		/** How it is now; null where the details say that above already. */
		now?: Snippet<[Selection]> | null;
		live: LiveIndex | null;
		status: StatusReport | null;
		span: ProblemSpan | null;
		oncall: OnCall | null;
		ownership: Ownership | null;
		windows: Window[];
		comparison: Comparison | null;
		changes: Change[];
	} = $props();

	const item = $derived<Selection>({ kind: 'site', id: site.code });
	const of = $derived(target('site', site.code));
	const local = $derived(siteZone(index, item));
	const devices = $derived(index.devicesBySite.get(site.code) ?? []);
	const list = $derived(listDevices(devices, live));
	const ways = $derived(waysOut(index, site.code));
	const circuits = $derived(live ? circuitsWorstFirst(ways, live) : []);

	const networks = $derived.by(() => {
		const { networksAt, slices } = layersOf(index);
		const names = networksAt.get(site.code) ?? [];
		const rows = names.map((name) => {
			const report = statusOf(status, name);
			return {
				name,
				id: name as string | null,
				depth: slices.get(name)?.depth ?? 0,
				here: report ? siteStatus(report, site.code) : null
			};
		});
		if (!status || !names.length) return rows;
		const whole = siteStatus(status.whole, site.code);
		return [{ name: status.whole.name, id: null, depth: 0, here: whole }, ...rows];
	});
	/** How many are in trouble, on the line that opens them. */
	const troubled = $derived(
		statusCounts(
			networks.flatMap((n) => (n.here && n.here.status !== 'operational' ? [n.here] : []))
		)
	);

	let allCircuits = $state(false);
	let allWays = $state(false);

	/** A link's circuit: its ID first, as the carrier's name is what can be cut short. */
	function circuitText(link: Link): string {
		return link.circuit ? [cidOf(link), link.circuit.carrier].filter(Boolean).join(' · ') : '';
	}

	/** How many of some devices are up, and how many no one watches: never one for the other. */
	function sayHealth(some: Device[]): string {
		if (!live) return '';
		const { counts } = groupHealth(
			live,
			some.map((d) => d.name)
		);
		const said = (['up', 'unmonitored'] as const).filter((h) => counts[h] > 0);
		return `: ${said.map((h) => `${counts[h]} ${HEALTH_LABEL[h].toLowerCase()}`).join(', ')}`;
	}
</script>

{#snippet deviceRow(device: Device, health: DeviceHealth | null)}
	<li>
		{#if health}
			<span role="img" aria-label={HEALTH_LABEL[health]} title={HEALTH_LABEL[health]}>
				{@render healthMark(health)}
			</span>
		{:else}
			<span class="dot" style:--role={ROLE_COLOR[device.role]}></span>
		{/if}
		{@render deviceLink(device.name)}
		<span class="muted">{ROLE_LABEL[device.role]}</span>
	</li>
{/snippet}

<h2>{site.code} · {site.name}</h2>
{@render overridden(of)}
<SitePosition {site} />
{#if local}<dl><LocalTime zone={local.zone} /></dl>{/if}
{@render now?.(item)}
<OnCallFor {index} {oncall} {ownership} {item} />

{#if live && circuits.length}
	<h3>Circuits ({circuits.length})</h3>
	<table class="circuits">
		<thead>
			<tr>
				<th>Circuit</th>
				<th title="Percent of capacity, out of and into this site">Out / in</th>
			</tr>
		</thead>
		<tbody>
			{#each allCircuits ? circuits : circuits.slice(0, FOLD) as c (c.link.id)}
				{const says = $derived(linkSays(linkLive(live, c.link)))}
				{const at = $derived(loadAt(live, c.link, c.local))}
				{const since = $derived(wrongSince(c.link.id, span))}
				<tr onclick={() => select({ kind: 'links', ids: [c.link.id] }, true)}>
					<td title="{named(linkName(c.link))} · {c.link.circuit?.carrier}">
						<span role="img" aria-label={says.label} title={says.label}>
							{@render healthMark(says.health, says.glyph)}
						</span>
						<button
							class="link"
							onclick={(e) => {
								e.stopPropagation();
								select({ kind: 'links', ids: [c.link.id] }, true);
							}}
						>
							{cidOf(c.link) ?? named(linkEnds(c.link))}
						</button>
						<span class="muted">· {c.link.circuit?.carrier}</span>
					</td>
					<td title={since}>
						{@render load(at.health, at.out, at.in)}
						{#if since}<span class="muted">· {since}</span>{/if}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
	<ShowAll count={circuits.length} bind:whole={allCircuits} />
{/if}

<p class="actions">
	<button
		title="Show the site's devices in the hierarchy and topology views"
		onclick={() =>
			expandedSites.has(site.code) ? expandedSites.delete(site.code) : expandedSites.add(site.code)}
	>
		{expandedSites.has(site.code) ? 'Collapse site' : 'Expand site'}
	</button>
	<button onclick={() => showNeighborhood({ kind: 'site', id: site.code })}>
		Show neighborhood
	</button>
	{@render whatIf(item, 'What if it fails?')}
	{@render planButton(item)}
</p>

{#if ways.length}
	<h3>Links to other sites ({ways.length})</h3>
	<table class="ways">
		<thead><tr><th>Local</th><th>Remote, circuit</th><th>Speed</th></tr></thead>
		<tbody>
			{#each allWays ? ways : ways.slice(0, FOLD) as n (n.link.id)}
				<!-- Two lines in each cell on purpose, so no row wraps where it happens to. -->
				<tr onclick={() => select({ kind: 'links', ids: [n.link.id] }, true)}>
					<td>
						<div>{@render deviceLink(n.local.device)}</div>
						<div class="mono">
							{shortInterface(n.local.interface)}
							{#if n.local.lag}<span class="tag">{shortInterface(n.local.lag)}</span>{/if}
						</div>
					</td>
					<td>
						<div>
							{#if isDeviceEnd(n.remote)}
								{@render siteLink(siteOf(index, n.remote.device))}
								{@render deviceLink(n.remote.device)}
								<span class="mono">{shortInterface(n.remote.interface)}</span>
								{#if n.remote.lag}<span class="tag">{shortInterface(n.remote.lag)}</span>{/if}
							{:else}
								{@render beyondLink(n.remote, index)}
								{#if 'external' in n.remote && n.remote.interface}
									<span class="mono">{n.remote.interface}</span>
								{/if}
							{/if}
						</div>
						<div class="muted" title={circuitText(n.link)}>{circuitText(n.link)}</div>
					</td>
					<td>{formatSpeed(n.link.speed_mbps)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
	<ShowAll count={ways.length} bind:whole={allWays} />
{/if}

{#if devices.length}
	<h3>Devices ({devices.length})</h3>
	<p class="roles">
		{#each ROLES as role (role)}
			{const count = $derived(devices.filter((d) => d.role === role).length)}
			{#if count}
				<span class="role" style:--role={ROLE_COLOR[role]}>{count} {ROLE_LABEL[role]}</span>
			{/if}
		{/each}
	</p>
	{#if list.listed.length}
		<ul class="devices">
			{#each list.listed as d (d.device.name)}{@render deviceRow(d.device, d.health)}{/each}
		</ul>
	{/if}
	{#each list.roles as r (r.role)}
		<Part title="{ROLE_LABEL[r.role]} ({r.devices.length}){sayHealth(r.devices)}" folded>
			<ul class="devices">
				{#each r.devices as d (d.name)}
					{@render deviceRow(d, live ? deviceHealth(live, d.name) : null)}
				{/each}
			</ul>
		</Part>
	{/each}
{/if}

<div class="parts">
	{#if networks.length}
		<Part title="Networks ({networks.length}){troubled ? `: ${troubled}` : ''}" folded>
			<table class="site-networks">
				<tbody>
					{#each networks as n (n.id)}
						<tr onclick={() => n.id !== null && select({ kind: 'network', id: n.id }, true)}>
							<td>
								{#if n.id !== null}<span class="depth" style:--depth={depthColor(n.depth)}
									></span>{/if}{n.name}
							</td>
							{#if n.here}
								<td style:color={statusInk(n.here.status)}>{n.here.word}</td>
								<td class="muted reason">{named(n.here.reason)}</td>
							{/if}
						</tr>
					{/each}
				</tbody>
			</table>
		</Part>
	{/if}
	{#if factCount(of)}
		<Part title="Facts ({factCount(of)})" folded>{@render facts(of)}</Part>
	{/if}
	<MaintenanceFor {index} {windows} {item} folded />
	<DiscoveryFor {index} {comparison} {changes} {item} folded />
	<OverridesFor {of} {index} folded />
</div>

<style>
	h2 {
		margin: 0 24px 6px 0;
		font-size: 17px;
		word-break: break-all;
	}
	h3 {
		margin: 14px 0 6px;
		font-size: 13px;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 2px 12px;
		margin: 4px 0 8px;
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
	/* One line for each circuit, and two for each link, whatever is in them. */
	.circuits,
	.ways {
		table-layout: fixed;
	}
	.circuits th:first-child {
		width: 46%;
	}
	.ways th:first-child {
		width: 30%;
	}
	.ways th:last-child {
		width: 14%;
	}
	.circuits td,
	.ways td div {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.ways td div {
		min-height: 1.4em;
	}
	.site-networks td:not(.reason) {
		white-space: nowrap;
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
		margin: 6px 0;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin: 10px 0;
	}
	.actions :global(button) {
		white-space: nowrap;
	}
	.devices {
		columns: 2;
		list-style: none;
		margin: 6px 0;
		padding: 0;
	}
	.devices li {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		break-inside: avoid;
		padding: 1px 0;
	}
	.dot,
	.depth {
		display: inline-block;
		width: 8px;
		height: 8px;
		margin-right: 6px;
		border-radius: 2px;
		background: var(--role);
	}
	.depth {
		border-radius: 50%;
		background: var(--depth);
	}
	.parts {
		margin-top: 14px;
	}
</style>
