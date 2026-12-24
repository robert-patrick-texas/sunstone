<!--
@component
Under a list that shows its first rows: a button for all of them, and back.
Nothing where there are no more.
-->
<script module lang="ts">
	/** Rows a list of the details shows before it is asked for all of them. */
	export const FOLD = 5;
</script>

<script lang="ts">
	let {
		count,
		first = FOLD,
		whole = $bindable()
	}: { count: number; /** Rows it shows before that. */ first?: number; whole: boolean } = $props();
</script>

{#if count > first}
	<p>
		<button class="link" aria-expanded={whole} onclick={() => (whole = !whole)}>
			{whole ? `Show the first ${first}` : `Show all ${count}`}
		</button>
	</p>
{/if}

<style>
	p {
		margin: 4px 0;
	}
</style>
