<!--
@component
Whom to call about a problem: the team that owns it, whether it is urgent,
and who is on call for it, with their phone. Before a page, it says whom one
would go to; after, who has been told, who is next and when, or why
escalation stopped. Sunstone only records the page and escalates it on
paper: nothing is sent. For circuits, it gives the carrier's NOC. When
replaying, it shows the page as it stood then.
-->
<script lang="ts">
	import type { Problem } from './api/analysis.ts';
	import { withdrawPage, type OnCall } from './api/oncall.ts';
	import { carriersFor, linksOf, personOf, wouldPage } from './oncall.ts';
	import { showTeam, ui } from './state.svelte.ts';
	import { clock } from './time.svelte.ts';
	import type { TopologyIndex } from './topology.ts';

	const {
		index,
		problem,
		oncall,
		onchange
	}: {
		index: TopologyIndex;
		problem: Problem;
		oncall: OnCall | null;
		/** Called after a page is withdrawn. */
		onchange: () => void;
	} = $props();

	let failure = $state<string | null>(null);

	const team = $derived(oncall?.teams.find((t) => t.id === problem.team));
	const onDuty = $derived(oncall && team ? personOf(oncall, team.now.primary) : undefined);
	const steps = $derived(oncall && team ? wouldPage(oncall, team) : []);
	// An outage's circuits are where reach stops; a link problem's are its own.
	const carriers = $derived(
		oncall
			? carriersFor(
					oncall,
					index,
					problem.impact ? [...problem.impact.failed.links] : linksOf(problem.target)
				)
			: []
	);
	const name = (id: string) => (oncall ? personOf(oncall, id).name : id);
	const after = (minutes: number) => (minutes ? `after ${minutes} min` : 'at once');

	async function withdraw(): Promise<void> {
		try {
			await withdrawPage(problem.id);
			failure = null;
			onchange();
		} catch (err) {
			failure = err instanceof Error ? err.message : String(err);
		}
	}
</script>

{#if oncall && team}
	<div class="routing" role="group" aria-label="Paging">
		<h3>Whom to call</h3>
		<p>
			<span class={['phase', { urgent: problem.urgency === 'high' }]}>
				{problem.urgency === 'high' ? 'Urgent' : 'Not urgent'}
			</span>
			<button class="link" onclick={() => showTeam(team.id)}>{team.name}</button>
			· {onDuty?.name}
			{#if onDuty?.phone}
				<a class="mono" href="tel:{onDuty.phone.replaceAll(' ', '')}">{onDuty.phone}</a>
			{/if}
		</p>
		{#if problem.paging}
			{const paging = $derived(problem.paging)}
			<ol class="notices">
				{#each paging.notified as n (n.to + n.at)}
					<li>
						Paged <b>{name(n.person)}</b> <span class="muted">({n.to}) at {clock(n.at)}</span>
					</li>
				{/each}
			</ol>
			<p class="muted">
				{#if paging.stopped === 'acknowledged'}
					Escalation stopped: someone acknowledged it.
				{:else if paging.stopped === 'cleared'}
					Escalation stopped: the problem cleared.
				{:else if paging.next}
					Pages {name(paging.next.person)} ({paging.next.to}) at {clock(paging.next.at)} unless someone
					acknowledges it first.
				{:else}
					Everyone in the escalation policy has been paged.
				{/if}
				Sent by {paging.page.by} at {clock(paging.page.at)}.
			</p>
			{#if ui.at === null && !paging.stopped}
				<p><button class="link" onclick={withdraw}>Withdraw page</button></p>
			{/if}
		{:else if ui.at === null}
			<p class="muted">
				A page would go to {steps
					.map((s) => `${s.person.name} (${s.to}) ${after(s.afterMin)}`)
					.join(', then ')}, unless someone acknowledges it.
			</p>
		{/if}
		{#each carriers.slice(0, 3) as c (c.link)}
			<p>
				{c.carrier}
				<span class="muted">
					{#if c.circuit}· circuit <span class="mono">{c.circuit}</span>{/if}
					{#if c.ours}· ours <span class="mono">{c.ours}</span>{/if}
				</span>
				{#if c.contact}
					· NOC <a class="mono" href="tel:{c.contact.phone.replaceAll(' ', '')}">
						{c.contact.phone}
					</a>
				{/if}
			</p>
		{/each}
		{#if failure}<p class="notice t-message t-error" role="alert">{failure}</p>{/if}
	</div>
{/if}

<style>
	.routing {
		margin: 8px 0;
		padding: 6px 8px;
		border: 1px solid var(--border);
		border-radius: var(--radius-small);
	}
	h3 {
		margin: 0 0 4px;
		font-size: 13px;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	p {
		margin: 4px 0;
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
	.phase.urgent {
		border-color: var(--edge-error);
		color: var(--ink);
	}
	.notices {
		margin: 4px 0;
		padding-left: 18px;
	}
	.muted {
		color: var(--ink-muted);
	}
	.mono {
		font-family: var(--font-mono);
		font-size: 12px;
	}
</style>
