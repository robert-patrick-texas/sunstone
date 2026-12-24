<!--
@component
Pieces that the details of a device, a site, and a link share: a state's
badge, a load, names that select and bring what they name into view, and the
buttons for "what if" and planned work. Nothing is drawn by the component
itself: take the snippets.
-->
<script module lang="ts">
	import type { Endpoint, FarEnd, Link } from './api/topology.ts';
	import { HEALTH_LABEL, linkLive, type DeviceHealth, type LiveIndex } from './live.ts';
	import { shown } from './overrides.svelte.ts';
	import {
		addFailure,
		planMaintenance,
		select,
		ui,
		type AnySelection,
		type Failure,
		type Selection
	} from './state.svelte.ts';
	import { term } from './terms.ts';
	import { HEALTH_COLOR, HEALTH_GLYPH, utilColor } from './theme.svelte.ts';
	import { endName, isDeviceEnd, shortInterface, type TopologyIndex } from './topology.ts';

	export {
		beyondLink,
		deviceLink,
		endpoint,
		healthBadge,
		healthMark,
		load,
		planButton,
		siteLink,
		whatIf
	};

	const LINK_STATE: Record<string, string> = {
		down: 'down',
		nodata: 'no data',
		unmonitored: 'not monitored'
	};

	/** Load on a link as seen leaving and entering one of its ends. */
	export function loadAt(l: LiveIndex, link: Link, end: Endpoint) {
		const state = linkLive(l, link);
		const fromA = link.a.device === end.device && link.a.interface === end.interface;
		return {
			health: state.health,
			out: fromA ? state.aToB : state.bToA,
			in: fromA ? state.bToA : state.aToB
		};
	}

	/** Select a name in the panel; the click must not also reach its row, which selects the link. */
	export function follow(e: MouseEvent, target: AnySelection): void {
		e.stopPropagation();
		select(target, true);
	}

	/** Whether a "what if" has something already. */
	function added(item: Failure): boolean {
		return ui.whatIf.some((f) => JSON.stringify(f) === JSON.stringify(item));
	}

	/** What a link's far end is when it is no device of ours. */
	function beyond(end: FarEnd): AnySelection {
		return 'transport' in end
			? { kind: 'transport', id: end.transport }
			: { kind: 'external', id: endName(end) };
	}
</script>

{#snippet healthMark(health: DeviceHealth, glyph = HEALTH_GLYPH[health])}
	<i class={['mark', { hollow: health === 'unmonitored' }]} style:--c={HEALTH_COLOR[health]}>
		{glyph}
	</i>
{/snippet}

{#snippet healthBadge(
	health: DeviceHealth,
	text = HEALTH_LABEL[health],
	glyph = HEALTH_GLYPH[health]
)}
	<span class="health">{@render healthMark(health, glyph)}{text}</span>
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

{#snippet siteLink(code: string)}
	<button class="link" onclick={(e) => follow(e, { kind: 'site', id: code })}>{code}</button>
{/snippet}

{#snippet beyondLink(end: FarEnd, index: TopologyIndex)}
	<button class="link" onclick={(e) => follow(e, beyond(end))}>
		{'transport' in end ? end.transport : shown(endName(end))}
	</button>
	<span class="tag outside">
		{'transport' in end ? term(index, 'transport') : term(index, 'external')}
	</span>
{/snippet}

{#snippet endpoint(end: FarEnd, index: TopologyIndex)}
	{#if isDeviceEnd(end)}
		{@render deviceLink(end.device)}
		<span class="mono">{shortInterface(end.interface)}</span>
		{#if end.lag}<span class="tag">{shortInterface(end.lag)}</span>{/if}
	{:else}
		{@render beyondLink(end, index)}
		{#if 'external' in end && end.interface}<span class="mono">{end.interface}</span>{/if}
	{/if}
{/snippet}

{#snippet whatIf(item: Failure, label: string, adding = 'Add to what if')}
	<button disabled={added(item)} onclick={() => addFailure($state.snapshot(item))}>
		{added(item) ? 'In what if' : ui.whatIf.length ? adding : label}
	</button>
{/snippet}

{#snippet planButton(item: Selection)}
	<button onclick={() => planMaintenance([$state.snapshot(item)])}>Plan maintenance…</button>
{/snippet}

<style>
	.health {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		margin-right: 10px;
		vertical-align: middle;
	}
	.mark {
		flex: none;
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
		/* The same whether or not there is a glyph in it. */
		vertical-align: middle;
	}
	.mark.hollow {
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
	.tag.outside {
		border-style: dashed;
		border-color: var(--edge-neutral);
	}
</style>
