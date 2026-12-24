<!--
@component
The maintenance windows that touch what is selected: open, coming up, or
ended in the last day.
-->
<script lang="ts">
	import type { Window } from './api/operations.ts';
	import { phaseOf, span, windowsFor } from './maintenance.ts';
	import Part from './Part.svelte';
	import type { Selection } from './state.svelte.ts';
	import type { TopologyIndex } from './topology.ts';

	const {
		index,
		windows,
		item,
		folded = false
	}: {
		index: TopologyIndex;
		windows: Window[];
		item: Selection;
		/** Whether it is one line that opens. */
		folded?: boolean;
	} = $props();

	const RECENT_MS = 24 * 60 * 60_000;
	const PHASE = { open: 'Open now', upcoming: 'Coming up', ended: 'Ended' };

	const found = $derived.by(() => {
		const now = Date.now();
		return windowsFor(index, windows, item)
			.map((w) => ({ w, phase: phaseOf(w, now) }))
			.filter(({ w, phase }) => phase !== 'ended' || now - Date.parse(w.end) < RECENT_MS);
	});
	/** Folded, the line says when work is open: it can be why something is down. */
	const title = $derived(
		`Maintenance (${found.length})` +
			(folded && found.some((f) => f.phase === 'open') ? ': open now' : '')
	);
</script>

{#if found.length}
	<Part {title} {folded}>
		<ul>
			{#each found as { w, phase } (w.id)}
				<li>
					<span class="phase {phase}">{PHASE[phase]}</span>
					{w.title} <span class="muted">· {span(w)} · {w.by}</span>
				</li>
			{/each}
		</ul>
	</Part>
{/if}

<style>
	ul {
		margin: 4px 0;
		padding: 0;
		list-style: none;
	}
	li {
		margin: 3px 0;
	}
	.phase {
		display: inline-block;
		margin-right: 6px;
		padding: 0 6px;
		border: 1px solid var(--border);
		border-radius: var(--radius-pill);
		color: var(--ink-muted);
		font-size: 11px;
	}
	.phase.open {
		border-color: var(--series-in);
		color: var(--ink);
	}
	.muted {
		color: var(--ink-muted);
	}
</style>
