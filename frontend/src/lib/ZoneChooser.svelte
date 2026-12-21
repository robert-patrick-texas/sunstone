<!--
@component
Choose the zone every time shows in: the master zone, the selected site's
zone, or another zone the sites use. The button names the zone shown; away
from the master zone it takes the accent color, and its hover text and
spoken name say so, so no one takes a site's time for the master time. The link carries the choice. Escape, a click elsewhere, or
moving the focus away closes the list.
-->
<script lang="ts">
	import { ui } from './state.svelte.ts';
	import { shownZone, zoneLabel, zoneName, zones } from './time.svelte.ts';
	import type { TopologyIndex } from './topology.ts';
	import { onMaster, viewZone, zoneChoices } from './zones.ts';

	const { index }: { index: TopologyIndex } = $props();

	let root: HTMLDivElement;
	let toggle: HTMLButtonElement;
	let open = $state(false);
	const choices = $derived(zoneChoices(index, zones.master, ui.selection));

	function pick(zone: string): void {
		zones.view = viewZone(zone);
		open = false;
	}

	function onWindowClick(e: MouseEvent): void {
		if (open && e.target instanceof Node && !root.contains(e.target)) open = false;
	}

	// Before the page's keys, so Escape closes the list and clears nothing else.
	function onWindowKey(e: KeyboardEvent): void {
		if (!open || e.key !== 'Escape') return;
		e.preventDefault();
		if (root.contains(document.activeElement)) toggle.focus();
		open = false;
	}

	function onFocusOut(e: FocusEvent): void {
		if (!(e.relatedTarget instanceof Node && root.contains(e.relatedTarget))) open = false;
	}
</script>

<svelte:window onclick={onWindowClick} onkeydowncapture={onWindowKey} />

<div class="menu" bind:this={root} onfocusout={onFocusOut}>
	<button
		bind:this={toggle}
		class={{ away: !onMaster() }}
		aria-label={onMaster() ? undefined : `${zoneName()} · not master`}
		aria-expanded={open}
		title={onMaster()
			? `Times in ${zoneLabel(shownZone())}, the master zone`
			: `Times in ${zoneLabel(shownZone())}, not the master zone (${zoneLabel(zones.master)})`}
		onclick={() => (open = !open)}
	>
		{zoneName()}
	</button>
	{#if open}
		<!-- Focusable, so a click on it where buttons take no focus keeps the focus here. -->
		<div class="popover" role="dialog" aria-label="Time zone" tabindex="-1">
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
		</div>
	{/if}
</div>

<style>
	.menu {
		position: relative;
	}
	button {
		white-space: nowrap;
	}
	button.away {
		border-color: var(--accent);
		color: var(--accent);
	}
	.popover {
		position: absolute;
		top: calc(100% + 6px);
		left: 0;
		z-index: 20;
		width: 260px;
		padding: 10px;
		background: var(--panel);
		border: 1px solid var(--border);
		border-radius: 8px;
		box-shadow: 0 8px 24px rgb(0 0 0 / 0.4);
	}
	ul {
		list-style: none;
		margin: 6px 0 0;
		padding: 0;
		max-height: 340px;
		overflow-y: auto;
	}
	li button {
		display: flex;
		align-items: baseline;
		gap: 8px;
		width: 100%;
		margin: 1px 0;
		text-align: left;
	}
	li button[aria-pressed='true'] {
		background: var(--panel-2);
		border-color: var(--live);
	}
	b {
		min-width: 3em;
	}
	.hint {
		color: var(--muted);
		font-size: 12px;
		margin: 0;
	}
	li .hint {
		margin-left: auto;
	}
</style>
