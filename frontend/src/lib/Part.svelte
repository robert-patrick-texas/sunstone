<!--
@component
A part of the details under its heading, with its count. Folded, it is one
line that opens: for what most readers skip.
-->
<script lang="ts">
	import { tick, untrack, type Snippet } from 'svelte';

	const {
		title,
		folded = false,
		open = false,
		children
	}: {
		/** With its count, such as "Networks (3)". */
		title: string;
		folded?: boolean;
		/** Opens a folded part, when it becomes true too; whoever reads closes it. */
		open?: boolean;
		children: Snippet;
	} = $props();

	// Bound, so a part someone opened stays open as what it is about changes.
	let shown = $state(untrack(() => open));
	$effect(() => {
		if (open) shown = true;
	});

	let details = $state<HTMLDetailsElement>();

	/** Open a folded part, bring it into view, and put the focus on its line. */
	export async function reveal(): Promise<void> {
		shown = true;
		await tick();
		details?.scrollIntoView({ block: 'nearest' });
		details?.querySelector('summary')?.focus({ preventScroll: true });
	}
</script>

{#if folded}
	<details bind:this={details} bind:open={shown}>
		<summary>{title}</summary>
		{@render children()}
	</details>
{:else}
	<h3>{title}</h3>
	{@render children()}
{/if}

<style>
	/* As the details panel's own headings. */
	h3 {
		margin: 16px 0 6px;
		font-size: 13px;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	details {
		margin: 0;
		padding: 5px 0;
		border-top: 1px solid var(--border);
	}
	summary {
		cursor: pointer;
	}
</style>
