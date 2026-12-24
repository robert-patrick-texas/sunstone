<!--
@component
The zones every time can show in: the master zone, the selected site's zone,
and each other zone the sites use. Choosing one shows every time in it, and
the link carries the choice.
-->
<script lang="ts">
	import { ui } from './state.svelte.ts';
	import { shownZone, zoneLabel, zoneName, zones } from './time.svelte.ts';
	import type { TopologyIndex } from './topology.ts';
	import { viewZone, zoneChoices } from './zones.ts';

	const { index, onpick }: { index: TopologyIndex; /** Called once chosen. */ onpick: () => void } =
		$props();
	const choices = $derived(zoneChoices(index, zones.master, ui.selection));

	function pick(zone: string): void {
		zones.view = viewZone(zone);
		onpick();
	}
</script>

<p class="hint">Show times in</p>
<ul>
	{#each choices as c (c.zone)}
		<li>
			<button aria-pressed={c.zone === shownZone()} onclick={() => pick(c.zone)}>
				<b>{zoneName(undefined, c.zone)}</b>
				{zoneLabel(c.zone)}
				<span class="hint">{c.master ? 'master' : (c.site ?? '')}</span>
			</button>
		</li>
	{/each}
</ul>

<style>
	ul {
		list-style: none;
		margin: 6px 0 0;
		padding: 0;
		max-height: 340px;
		overflow-y: auto;
	}
	button {
		display: flex;
		align-items: baseline;
		gap: 8px;
		width: 100%;
		margin: 1px 0;
		border-color: var(--border);
		text-align: left;
		white-space: nowrap;
	}
	button[aria-pressed='true'] {
		color: var(--ink);
		background: var(--fill-selected);
		border-color: var(--action);
	}
	b {
		min-width: 3em;
	}
	.hint {
		color: var(--ink-muted);
		font-size: 12px;
		margin: 0;
	}
	li .hint {
		margin-left: auto;
	}
</style>
