<!--
@component
Page whoever is on call for the team that owns a problem, before anyone has.
Sunstone only records the page and escalates it on paper: nothing is sent.
Whom it would go to, and how it went, is in Routing.
-->
<script lang="ts">
	import { untrack } from 'svelte';
	import type { Problem } from './api/analysis.ts';
	import { sendPage, type OnCall } from './api/oncall.ts';
	import { wouldPage } from './oncall.ts';
	import { rememberName, ui } from './state.svelte.ts';

	const {
		problem,
		oncall,
		onchange
	}: {
		problem: Problem;
		oncall: OnCall | null;
		/** Called after a page is sent. */
		onchange: () => void;
	} = $props();

	let failure = $state<string | null>(null);
	let busy = $state(false);
	// Asked for once, if the browser does not know it yet, and kept while it
	// is typed; but not while the acknowledgement form above asks for it.
	const unnamed = !untrack(() => ui.person.trim());
	const askName = $derived(unnamed && problem.ack !== null && problem.ack !== undefined);

	const team = $derived(oncall?.teams.find((t) => t.id === problem.team));
	const first = $derived(oncall && team ? wouldPage(oncall, team)[0] : undefined);

	async function page(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		if (!ui.person.trim()) {
			failure = 'Give your name in the box above first.';
			return;
		}
		rememberName(ui.person.trim());
		busy = true;
		try {
			await sendPage(problem.id, ui.person, location.href);
			failure = null;
			onchange();
		} catch (err) {
			failure = err instanceof Error ? err.message : String(err);
		} finally {
			busy = false;
		}
	}
</script>

{#if team && !problem.paging}
	<form onsubmit={page}>
		{#if askName}
			<input
				bind:value={ui.person}
				required
				maxlength="64"
				placeholder="Your name"
				aria-label="Your name"
				autocomplete="name"
			/>
		{/if}
		<button type="submit" class="t-primary" disabled={busy}>
			Page {first?.person.name ?? team.name}
		</button>
		<span class="note">
			Simulated: Sunstone records the page and escalates it; nothing is sent.
		</span>
	</form>
	{#if failure}<p class="notice t-message t-error" role="alert">{failure}</p>{/if}
{/if}

<style>
	form {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px;
		margin: 6px 0 4px;
	}
	input {
		flex: 1 1 120px;
		padding: 3px 6px;
	}
	.note {
		flex: 1 1 160px;
		color: var(--ink-muted);
		font-size: 11px;
	}
</style>
