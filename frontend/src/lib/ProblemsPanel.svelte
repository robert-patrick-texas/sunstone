<!--
@component
Problems in the live state shown (now, or a replayed moment), most urgent
first, grouped by kind or by region. The server finds them, once per moment
for every viewer. High-priority problems come first, on their own, marked
High. Each says since when it has been there, or how far back history goes
when it began before that, and who has it: who is on it, whom it paged, or
no one. Within each kind, problems someone has acknowledged, then ones that
planned maintenance accounts for, come after the rest, dimmed and marked.
An outage or link down names the networks it takes something from, and
what: what fixing it would bring back; a link someone downstream answers
for first says who. After the problems, what they do, as two lines that
open: the networks not working as they should (the whole network and named
networks degraded or offline, or working over something degraded), and the
resources degraded or offline. With networks chosen in the header, only
their problems are listed, and only they and the networks beneath them;
every resource stays listed, since none belongs to a network. Clicking a
problem selects it, brings it into view, and shows its impact in every
view; clicking it again stops showing the impact.
-->
<script lang="ts">
	import { problemNetworks } from './across.ts';
	import type { Problem, ProblemSpan } from './api/analysis.ts';
	import type { OnCall } from './api/oncall.ts';
	import type { Window } from './api/operations.ts';
	import { personOf } from './oncall.ts';
	import { named } from './overrides.svelte.ts';
	import { grouped, handling, MARK } from './problem-kinds.ts';
	import { resourcesNeeding } from './resources.ts';
	import { scopeOf } from './scope.ts';
	import { sinceWhen } from './since.ts';
	import type { StatusReport } from './api/status.ts';
	import { select, showNetwork, showProblem, ui } from './state.svelte.ts';
	import {
		needing,
		STATUS_GLYPH,
		STATUS_LABEL,
		statusColor,
		statusCounts,
		statusWord
	} from './status.ts';
	import { HEALTH_COLOR } from './theme.svelte.ts';
	import type { TopologyIndex } from './topology.ts';

	const {
		index,
		problems,
		span,
		windows,
		oncall,
		status = null
	}: {
		index: TopologyIndex;
		problems: Problem[];
		/** The time their starts are told in; null before the first are fetched. */
		span: ProblemSpan | null;
		windows: Window[];
		oncall: OnCall | null;
		/** Every network's status, if known. */
		status?: StatusReport | null;
	} = $props();
	const scope = $derived(scopeOf(index, ui.networks));
	const networks = $derived(
		(status ? needing(status) : []).filter(
			(n) =>
				scope.networks.length === 0 ||
				(n.network !== null && (scope.networks.includes(n.network) || scope.under.has(n.network)))
		)
	);
	const resources = $derived(status ? resourcesNeeding(status) : []);
	const name = (id: string) => (oncall ? personOf(oncall, id).name : id);

	const groups = $derived(grouped(problems, { index, scope, by: ui.problemsBy }));
	const elsewhere = $derived(problems.length - groups.reduce((n, g) => n + g.items.length, 0));
	/** That no one is on a problem; its tags say who is, or what accounts for it. */
	const untaken = (p: Problem) =>
		handling(p) ? '' : p.paging && !p.paging.stopped ? 'No one on it yet' : 'No one on it';
	const titles = $derived(new Map(windows.map((w) => [w.id, w.title])));
	let list: HTMLElement;

	// Stepping through problems from the keyboard keeps the one shown in sight.
	$effect(() => {
		if (!ui.problem) return;
		list
			.querySelector(`[data-problem="${CSS.escape(ui.problem)}"]`)
			?.scrollIntoView({ block: 'nearest' });
	});
</script>

<section aria-label="Problems" bind:this={list}>
	<div class="head">
		{#if problems.length > 0}
			<div class="by" role="group" aria-label="Group problems">
				<button aria-pressed={ui.problemsBy === 'kind'} onclick={() => (ui.problemsBy = 'kind')}>
					By kind
				</button>
				<button
					aria-pressed={ui.problemsBy === 'region'}
					onclick={() => (ui.problemsBy = 'region')}
				>
					By region
				</button>
			</div>
		{/if}
		{#if problems.length === elsewhere}
			<p class="muted">
				{scope.networks.length ? `No problems in ${scope.networks.join(' or ')}` : 'Nothing wrong'}
				{ui.at ? 'at this moment' : 'in the latest snapshot'}.
			</p>
		{:else}
			<p class="muted">Click one to see its effects.</p>
		{/if}
	</div>
	{#if elsewhere > 0}
		<p class="muted">{elsewhere} not in {scope.networks.join(' or ')}.</p>
	{/if}
	{#each groups as group (group.key)}
		<h3>{group.label} ({group.items.length})</h3>
		<ul>
			{#each group.items as problem (problem.id)}
				{const across = $derived(problemNetworks(index, problem.networks))}
				<li>
					<button
						class={[
							'problem',
							{ handled: handling(problem) > 0, high: problem.priority === 'high' }
						]}
						data-problem={problem.id}
						aria-pressed={ui.problem === problem.id}
						onclick={() => showProblem(problem)}
					>
						<i style:--c={HEALTH_COLOR[MARK[problem.kind].health]} aria-hidden="true">
							{MARK[problem.kind].glyph}
						</i>
						<span>
							<span class="title">
								{#if problem.priority === 'high'}<b class="high-mark">High</b>{' '}{/if}{named(
									problem.title
								)}
							</span>
							{#if problem.detail}<span class="detail">{named(problem.detail)}</span>{/if}
							<span class="since">
								{[span && sinceWhen(problem, span), untaken(problem)].filter(Boolean).join(' · ')}
							</span>
							{#if problem.planned.length}
								<span class="tag planned">
									Planned: {problem.planned.map((id) => titles.get(id) ?? 'maintenance').join(', ')}
								</span>
							{/if}
							{#if problem.paging && !problem.paging.stopped}
								{const last = $derived(problem.paging.notified.at(-1))}
								<span class="tag paged">Paged{last ? `: ${name(last.person)}` : ''}</span>
							{/if}
							{#if problem.incident}
								<span class="tag incident">Incident {problem.incident}</span>
							{/if}
							{#if problem.ack}
								<span class="tag ack">
									On it: {problem.ack.by}{problem.ack.note ? ` · ${problem.ack.note}` : ''}
								</span>
							{/if}
							{#if across}<span class="detail">{named(across)}</span>{/if}
							{#if problem.responsible}
								<span class="detail">{named(problem.responsible)} answers first</span>
							{/if}
						</span>
					</button>
				</li>
			{/each}
		</ul>
	{/each}
	{#if networks.length}
		<details>
			<summary>Networks ({networks.length}): {statusCounts(networks)}</summary>
			<ul>
				{#each networks as n (n.network ?? '')}
					<li>
						<button
							class="problem"
							aria-pressed={n.network !== null &&
								ui.networks.length === 1 &&
								ui.networks[0] === n.network}
							onclick={() => (n.network ? showNetwork(n.network) : (ui.networks = []))}
						>
							<i style:--c={statusColor(n.status)} aria-hidden="true">
								{STATUS_GLYPH[n.status] || '*'}
							</i>
							<span>
								<span class="title">{n.name} {statusWord(n).toLowerCase()}</span>
								<span class="detail">
									{named([...n.reasons, ...n.caveats].slice(0, 2).join(' · '))}
								</span>
							</span>
						</button>
					</li>
				{/each}
			</ul>
		</details>
	{/if}
	{#if resources.length}
		<details>
			<summary>Resources ({resources.length}): {statusCounts(resources)}</summary>
			<ul>
				{#each resources as r (r.name)}
					<li>
						<button
							class="problem"
							aria-pressed={ui.selection?.kind === 'resource' && ui.selection.id === r.name}
							onclick={() => select({ kind: 'resource', id: r.name }, true)}
						>
							<i style:--c={statusColor(r.status)} aria-hidden="true">{STATUS_GLYPH[r.status]}</i>
							<span>
								<span class="title">{r.name} {STATUS_LABEL[r.status].toLowerCase()}</span>
								{#if r.reasons.length}<span class="detail">{named(r.reasons[0] ?? '')}</span>{/if}
							</span>
						</button>
					</li>
				{/each}
			</ul>
		</details>
	{/if}
</section>

<style>
	h3 {
		margin: 10px 4px 4px;
		font-size: 12px;
		font-weight: normal;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	.muted {
		margin: 0 4px;
		color: var(--ink-muted);
		font-size: 12px;
	}
	/* One row, so the first problem starts as high as it can. */
	.head {
		display: flex;
		align-items: center;
		gap: 4px;
		margin: 0 0 4px 4px;
	}
	.by {
		display: flex;
		flex: none;
		gap: 4px;
	}
	.by button {
		padding: 1px 8px;
		border-radius: var(--radius-pill);
		font-size: 12px;
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.problem {
		display: flex;
		gap: 8px;
		width: 100%;
		padding: 5px 6px;
		border-color: transparent;
		text-align: left;
	}
	/* High priority: a stripe, besides the mark in words. */
	.problem.high {
		box-shadow: inset 3px 0 0 var(--edge-attention);
	}
	.problem[aria-pressed='true'] {
		color: var(--ink);
		background: var(--fill-selected);
		border-color: var(--action);
	}
	i {
		flex: none;
		display: inline-grid;
		place-items: center;
		width: 16px;
		height: 16px;
		margin-top: 1px;
		border-radius: 50%;
		background: var(--c);
		color: var(--page);
		font-style: normal;
		font-size: 11px;
		font-weight: 700;
	}
	.title {
		display: block;
		word-break: break-word;
	}
	/* Someone is on it, or it was planned. Its mark fades, and its words stay readable. */
	.handled,
	.handled .tag {
		color: var(--ink-muted);
	}
	.handled i {
		opacity: 0.65;
	}
	.tag {
		display: block;
		margin-top: 2px;
		font-size: 11px;
		color: var(--ink);
	}
	.tag::before {
		content: '';
		display: inline-block;
		width: 6px;
		height: 6px;
		margin-right: 5px;
		border-radius: 50%;
		background: var(--series-in);
	}
	.tag.ack::before {
		background: var(--edge-attention);
	}
	.tag.paged::before {
		background: var(--path);
	}
	.tag.incident::before {
		background: var(--edge-error);
	}
	.detail,
	.since {
		display: block;
		font-size: 12px;
	}
	.detail {
		color: var(--ink-muted);
	}
	details {
		margin-top: 10px;
		border-top: 1px solid var(--border);
		padding-top: 8px;
	}
	summary {
		padding: 2px 4px;
		cursor: pointer;
	}
</style>
