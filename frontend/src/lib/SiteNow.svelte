<!--
@component
How a site is now: how it stands in the whole network, with the planned work
that accounts for it, and why; the named networks that are offline or
degraded there, which open the list of networks; the names of its devices
that are down, dropping packets, or not reporting, worst first, each with
since when; and how many devices are in each state.
-->
<script lang="ts">
	import type { ProblemSpan } from './api/analysis.ts';
	import type { Window } from './api/operations.ts';
	import type { StatusReport } from './api/status.ts';
	import { deviceLink, healthBadge, healthMark } from './DetailParts.svelte';
	import {
		byWorst,
		deviceHealth,
		groupHealth,
		HEALTH_LABEL,
		type DeviceHealth,
		type LiveIndex
	} from './live.ts';
	import { plannedHere } from './maintenance.ts';
	import { named } from './overrides.svelte.ts';
	import ShowAll from './ShowAll.svelte';
	import { wrongSince } from './since.ts';
	import { networksHere, networksInTrouble } from './site-networks.ts';
	import { siteStatus } from './status.ts';
	import type { TopologyIndex } from './topology.ts';

	const {
		index,
		code,
		live,
		status,
		span,
		windows,
		onnetworks
	}: {
		index: TopologyIndex;
		/** The site's code. */
		code: string;
		live: LiveIndex;
		/** Every network's status, if known. */
		status: StatusReport | null;
		/** Since when what is wrong has been so, if known. */
		span: ProblemSpan | null;
		/** Every maintenance window. */
		windows: Window[];
		/** Called to show the networks at the site. */
		onnetworks: () => void;
	} = $props();

	const HEALTHS: DeviceHealth[] = ['down', 'degraded', 'nodata', 'up', 'unmonitored'];
	/** Names before the rest are asked for: so few that the circuits below stay in the first window. */
	const FIRST = 3;
	const TROUBLE: DeviceHealth[] = ['down', 'degraded', 'nodata'];
	const AS_HEALTH = { operational: 'up', degraded: 'degraded', offline: 'down' } as const;

	const devices = $derived((index.devicesBySite.get(code) ?? []).map((d) => d.name));
	const here = $derived(status ? siteStatus(status.whole, code) : null);
	const { counts } = $derived(groupHealth(live, devices));
	const trouble = $derived(
		devices
			.map((name) => ({ name, health: deviceHealth(live, name) }))
			.filter((d) => TROUBLE.includes(d.health))
			.sort((x, y) => byWorst(x.health, y.health))
	);
	const networks = $derived(networksInTrouble(networksHere(index, status, code)));
	const planned = $derived(
		plannedHere(
			index,
			windows,
			{ kind: 'site', id: code },
			Date.parse(live.state.generated_at),
			trouble.map((d) => d.name)
		)
	);
	let whole = $state(false);
</script>

{#if here || planned}
	<p class="line">
		{#if here}{@render healthBadge(AS_HEALTH[here.status], here.word)}{/if}
		{#if planned}<span class="planned" title={planned}>{planned}</span>{/if}
		{#if here?.reason}
			<span class="muted" title={named(here.reason)}>{named(here.reason)}</span>
		{/if}
	</p>
{/if}
{#if networks}
	<p class="line">
		{@render healthMark(AS_HEALTH[networks.worst])}
		<button class="link" title="Networks here: {networks.whole}" onclick={onnetworks}>
			{networks.text}
		</button>
	</p>
{/if}
{#if trouble.length}
	<ul aria-label="Not as they should be">
		{#each whole ? trouble : trouble.slice(0, FIRST) as d (d.name)}
			{const since = $derived(wrongSince(d.name, span))}
			<li>
				{@render healthMark(d.health)}
				{@render deviceLink(d.name)}
				<span class="muted">{HEALTH_LABEL[d.health]}{since ? ` · ${since}` : ''}</span>
			</li>
		{/each}
	</ul>
{/if}
<div class="numbers">
	{#each HEALTHS as health (health)}
		{#if counts[health]}
			{@render healthBadge(health, `${counts[health]} ${HEALTH_LABEL[health]}`)}
		{/if}
	{/each}
	<ShowAll count={trouble.length} first={FIRST} bind:whole />
</div>

<style>
	/* One line each, whatever is in them, so the circuits below stay in the first window. */
	.line {
		display: flex;
		align-items: center;
		gap: 6px;
		margin: 4px 0;
	}
	.line > :global(*) {
		flex: none;
	}
	.line .planned,
	.line .muted,
	.line .link {
		flex: 0 1 auto;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	/* The reason gives way before the work that accounts for it. */
	.line .muted {
		flex-shrink: 100;
	}
	.planned {
		padding: 0 6px;
		border: 1px solid var(--series-in);
		border-radius: var(--radius-pill);
		font-size: 12px;
	}
	.numbers {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		margin: 6px 0;
	}
	ul {
		margin: 4px 0;
		padding: 0;
		list-style: none;
	}
	li {
		display: flex;
		align-items: center;
		gap: 6px;
		margin: 3px 0;
	}
	.muted {
		color: var(--ink-muted);
	}
</style>
