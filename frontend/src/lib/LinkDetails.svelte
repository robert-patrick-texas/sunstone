<!--
@component
Details of a link, or of several. One link in the order of the work: its
two ends; how it is now, with its load each way and its last 24 hours; whom
to call; its ends with their ports and its cable ID. Then parts that open:
its tags and labels, what carries it and what it is for, maintenance,
discovery, and overrides. Several links start with a row for each, and a
port channel with its own IDs and members.
-->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { Change } from './api/changes.ts';
	import type { Comparison } from './api/discovery.ts';
	import type { OnCall, Ownership } from './api/oncall.ts';
	import type { Window } from './api/operations.ts';
	import ConnectionFacts from './ConnectionFacts.svelte';
	import { carriersOf, idsOf, lagMembers, lagOf } from './connections.ts';
	import { endpoint, load, loadAt, planButton, whatIf } from './DetailParts.svelte';
	import DiscoveryFor from './DiscoveryFor.svelte';
	import type { LiveIndex } from './live.ts';
	import MaintenanceFor from './MaintenanceFor.svelte';
	import OnCallFor from './OnCallFor.svelte';
	import OverridesFor, {
		factCount,
		facts,
		linkHidden,
		locked,
		overridden
	} from './OverridesFor.svelte';
	import { named, shown, target, targetOf } from './overrides.svelte.ts';
	import Part from './Part.svelte';
	import { linkRating, PRIORITY_LABEL, ratingText } from './priorities.ts';
	import { select, type Selection } from './state.svelte.ts';
	import {
		endLetters,
		formatSpeed,
		linkEnds,
		linkName,
		shortInterface,
		type TopologyIndex
	} from './topology.ts';

	const {
		index,
		item,
		now = null,
		live,
		oncall,
		ownership,
		windows,
		comparison,
		changes
	}: {
		index: TopologyIndex;
		item: Extract<Selection, { kind: 'links' }>;
		/** How it is now; null where the details say that above already. */
		now?: Snippet<[Selection]> | null;
		live: LiveIndex | null;
		oncall: OnCall | null;
		ownership: Ownership | null;
		windows: Window[];
		comparison: Comparison | null;
		changes: Change[];
	} = $props();

	const links = $derived(item.ids.flatMap((id) => index.links.get(id) ?? []));
	const only = $derived(links.length === 1 ? links[0] : undefined);
	const ends = $derived(endLetters(links));
	const total = $derived(links.reduce((s, l) => s + l.speed_mbps, 0));
	const of = $derived(targetOf(item));
	const carriers = $derived(only ? carriersOf(only.circuit) : []);
	/** The ID on the cable itself, beside the ports it joins. */
	const cable = $derived(only ? idsOf(only).find((id) => id.field === 'cable_id') : undefined);
	const channel = $derived(links[0] ? lagOf(index.topology, links[0]) : null);
	const members = $derived(channel ? lagMembers(index.topology, channel) : []);
	/** The port channel, when the links are its members, all of them. */
	const lag = $derived(
		channel && links.length > 1 && members.every((m) => item.ids.includes(m.id)) ? channel : null
	);
</script>

{#snippet endsTable()}
	<table>
		<thead>
			<tr>
				<th>{ends.a} {ends.word}</th><th>{ends.b} {ends.word}</th><th>Speed</th>
				{#if live && !only}<th
						title="Percent of capacity, {ends.a} to {ends.b} and {ends.b} to {ends.a}"
					>
						{ends.a}→{ends.b} / {ends.b}→{ends.a}
					</th>{/if}
			</tr>
		</thead>
		<tbody>
			{#each links as link (link.id)}
				<tr>
					<td>{@render endpoint(link.a, index)}</td>
					<td>{@render endpoint(link.b, index)}</td>
					<td>
						{formatSpeed(link.speed_mbps)}
						{#if link.kind === 'wan'}<span class="wan">WAN</span>{/if}
					</td>
					{#if live && !only}
						{const at = $derived(loadAt(live, link, link.a))}
						<td class="nowrap">{@render load(at.health, at.out, at.in)}</td>
					{/if}
				</tr>
				{#if link.circuit && links.length > 1}
					<tr class="sub">
						<td colspan={live ? 4 : 3}>{named(linkName(link))} · {link.circuit.carrier}</td>
					</tr>
				{/if}
			{/each}
		</tbody>
	</table>
{/snippet}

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
{#if only}
	{@render now?.(item)}
{:else}
	{@render endsTable()}
{/if}
{#if lag}
	{const its = $derived(target('lag', lag.id))}
	<h3>Port channel</h3>
	{@render overridden(its)}
	<dl>
		<dt>Channel</dt>
		<dd>
			{shown(lag.a.device)}
			{shortInterface(lag.a.interface)} – {shown(lag.b.device)}
			{shortInterface(lag.b.interface)}
		</dd>
		{#each idsOf(lag) as id (id.label)}<dt>{id.label}</dt>
			<dd>
				<span class="mono">{id.value}</span>
				{#if id.field}{@render locked(its, id.field)}{/if}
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
{/if}
<OnCallFor {index} {oncall} {ownership} {item} />
{#if only}
	<h3>Ends</h3>
	{@render endsTable()}
	{#if cable}
		<dl>
			<dt>{cable.label}</dt>
			<dd>
				<span class="mono">{cable.value}</span>
				{@render locked(target('link', only.id), 'cable_id')}
			</dd>
		</dl>
	{/if}
{/if}
<p class="actions">
	{@render whatIf(item, only ? 'What if it fails?' : 'What if they fail?')}
	{#each carriers as carrier (carrier)}
		{@render whatIf(
			{ kind: 'carrier', id: carrier },
			`What if ${carrier} fails?`,
			`Add ${carrier} to what if`
		)}
	{/each}
	{@render planButton(item)}
</p>

<div class="parts">
	{#each [of, lag && target('lag', lag.id)] as its (its)}
		{#if its && factCount(its)}
			<Part title="Facts ({factCount(its)})" folded>{@render facts(its)}</Part>
		{/if}
	{/each}
	{#if only}<ConnectionFacts {index} item={{ kind: 'link', link: only }} folded />{/if}
	<MaintenanceFor {index} {windows} {item} folded />
	<DiscoveryFor {index} {comparison} {changes} {item} folded />
	{#if of}<OverridesFor {of} {index} folded />{/if}
	{#if lag}<OverridesFor of={target('lag', lag.id)} {index} folded />{/if}
</div>

<style>
	.kind {
		margin: 4px 0;
		color: var(--ink-muted);
		font-size: 12px;
	}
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
	p {
		margin: 4px 0;
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 2px 12px;
		margin: 8px 0;
	}
	dt,
	.muted {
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
	.members tbody tr:hover {
		cursor: pointer;
	}
	tr.sub td {
		color: var(--ink-muted);
		font-size: 12px;
		padding-top: 0;
	}
	.nowrap {
		white-space: nowrap;
	}
	.mono {
		font-family: var(--font-mono);
		font-size: 12px;
	}
	.wan {
		margin-left: 4px;
		padding: 0 4px;
		border: 1px solid var(--wan);
		border-radius: var(--radius-small);
		background: var(--surface-alt);
		color: var(--wan);
		font-size: 10px;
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
	.parts {
		margin-top: 14px;
	}
</style>
