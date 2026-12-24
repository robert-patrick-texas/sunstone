<!--
@component
How a link is now: up, down, or how high its load is, and since when, with
the planned work open on it or on a device at its end; its
load each way; and its load over the last 24 hours, as one of its ends saw
it. Clicking the graph replays that moment.
-->
<script lang="ts">
	import type { ProblemSpan } from './api/analysis.ts';
	import type { Window } from './api/operations.ts';
	import type { DeviceHistory } from './api/state.ts';
	import type { Link } from './api/topology.ts';
	import { healthBadge } from './DetailParts.svelte';
	import { linkHistory } from './history.ts';
	import { linkLive, linkSays, type LiveIndex } from './live.ts';
	import { plannedHere } from './maintenance.ts';
	import { shown } from './overrides.svelte.ts';
	import { wrongSince } from './since.ts';
	import { ui } from './state.svelte.ts';
	import { HEALTH_COLOR, SERIES_COLOR, utilColor } from './theme.svelte.ts';
	import TimeChart from './TimeChart.svelte';
	import { endLetters, endName, type TopologyIndex } from './topology.ts';

	const {
		index,
		link,
		live,
		span,
		windows,
		history,
		historyProblem
	}: {
		index: TopologyIndex;
		link: Link;
		live: LiveIndex;
		/** Since when what is wrong has been so, if known. */
		span: ProblemSpan | null;
		/** Every maintenance window. */
		windows: Window[];
		/** The last day of a device at one of its ends, or of another device. */
		history: DeviceHistory | null;
		/** Why there is none, if it could not be fetched. */
		historyProblem: string | null;
	} = $props();

	const ends = $derived(endLetters([link]));
	const state = $derived(linkLive(live, link));
	const says = $derived(linkSays(state));
	const since = $derived(wrongSince(link.id, span));
	const planned = $derived(
		plannedHere(
			index,
			windows,
			{ kind: 'links', ids: [link.id] },
			Date.parse(live.state.generated_at)
		)
	);
	const [a, b] = $derived([shown(link.a.device), shown(endName(link.b))]);
	const ways = $derived([
		{ way: `${ends.a}→${ends.b}`, title: `${a} to ${b}`, pct: state.aToB },
		{ way: `${ends.b}→${ends.a}`, title: `${b} to ${a}`, pct: state.bToA }
	]);
	const series = $derived(history ? linkHistory(history, link) : null);
	const down = $derived({ label: 'Down', color: HEALTH_COLOR.down });
</script>

<p>
	{@render healthBadge(says.health, says.label, says.glyph)}
	{#if since}<span class="muted">{since}</span>{/if}
	{#if planned}<span class="planned">{planned}</span>{/if}
</p>
{#if state.health === 'ok'}
	<dl>
		{#each ways as w (w.way)}
			<dt title={w.title}>{w.way}</dt>
			<dd>
				{#if w.pct === null}
					<span class="muted">no data</span>
				{:else}
					<span class="meter" aria-hidden="true">
						<i style:width="{Math.min(100, w.pct)}%" style:background={utilColor(w.pct)}></i>
					</span>
					<b>{Math.round(w.pct)}%</b>
				{/if}
			</dd>
		{/each}
	</dl>
{/if}
{#if history && series}
	<h3>Last 24 hours</h3>
	<TimeChart
		label="Load on the link over the last 24 hours, as seen from {shown(history.device)}"
		start={Date.parse(history.start)}
		step={history.step_s * 1000}
		series={[
			{ label: ways[0]!.way, color: SERIES_COLOR[0], values: series.aToB },
			{ label: ways[1]!.way, color: SERIES_COLOR[1], values: series.bToA }
		]}
		unit="%"
		max={100}
		levels={[80, 95]}
		strip={series.down.map((d) => (d ? down : null))}
		at={ui.at ? Date.parse(ui.at) : null}
		onpick={(time) => (ui.at = new Date(time).toISOString())}
	/>
{:else if historyProblem}
	<p class="muted">History unavailable: {historyProblem}</p>
{/if}

<style>
	p {
		margin: 4px 0;
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 2px 10px;
		margin: 6px 0;
	}
	dt {
		color: var(--ink-muted);
	}
	dd {
		display: flex;
		align-items: center;
		gap: 8px;
		margin: 0;
	}
	b {
		min-width: 3em;
		text-align: right;
		font-variant-numeric: tabular-nums;
	}
	.meter {
		flex: 1;
		height: 8px;
		border: 1px solid var(--border);
		border-radius: 2px;
	}
	.meter i {
		display: block;
		height: 100%;
	}
	h3 {
		margin: 10px 0 6px;
		font-size: 13px;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	.muted {
		color: var(--ink-muted);
	}
	.planned {
		display: inline-block;
		padding: 0 6px;
		border: 1px solid var(--series-in);
		border-radius: var(--radius-pill);
		font-size: 12px;
	}
</style>
