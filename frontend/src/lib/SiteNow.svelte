<!--
@component
How a site is now: how it stands in the whole network, with why; the names
of its devices that are down, dropping packets, or not reporting, worst
first, each with since when; and how many devices are in each state.
-->
<script lang="ts">
	import type { ProblemSpan } from './api/analysis.ts';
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
	import { named } from './overrides.svelte.ts';
	import ShowAll from './ShowAll.svelte';
	import { wrongSince } from './since.ts';
	import { siteStatus } from './status.ts';
	import type { TopologyIndex } from './topology.ts';

	const {
		index,
		code,
		live,
		status,
		span
	}: {
		index: TopologyIndex;
		/** The site's code. */
		code: string;
		live: LiveIndex;
		/** Every network's status, if known. */
		status: StatusReport | null;
		/** Since when what is wrong has been so, if known. */
		span: ProblemSpan | null;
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
	let whole = $state(false);
</script>

{#if here}
	<p class="line">
		{@render healthBadge(AS_HEALTH[here.status], here.word)}
		{#if here.reason}<span class="muted">{named(here.reason)}</span>{/if}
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
	<ShowAll count={trouble.length} first={FIRST} bind:whole />
{/if}
<p class="numbers">
	{#each HEALTHS as health (health)}
		{#if counts[health]}
			{@render healthBadge(health, `${counts[health]} ${HEALTH_LABEL[health]}`)}
		{/if}
	{/each}
</p>

<style>
	p {
		margin: 4px 0;
	}
	.numbers {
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
