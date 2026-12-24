<!--
@component
The zone every time shows in while that is not the master zone: a button that
names it, in amber, whose hover text and spoken name say that it is not the
master zone, so no one takes a site's time for the master time. It opens the
zones to choose from. On the master zone there is nothing to warn of, and the
choice is in the header's More menu. Escape, a click elsewhere, or moving the
focus away closes the list.
-->
<script lang="ts">
	import { shownZone, zoneLabel, zoneName, zones } from './time.svelte.ts';
	import type { TopologyIndex } from './topology.ts';
	import ZoneList from './ZoneList.svelte';
	import { onMaster } from './zones.ts';

	const {
		index,
		onmaster
	}: {
		index: TopologyIndex;
		/** Called when the master zone is chosen, as this button then goes away. */
		onmaster: () => void;
	} = $props();

	let root: HTMLDivElement;
	let toggle: HTMLButtonElement;
	let open = $state(false);

	function picked(): void {
		if (onMaster()) onmaster();
		else toggle.focus();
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
		class="t-badge t-attention"
		aria-label="{zoneName()} · not master"
		aria-expanded={open}
		title="Times in {zoneLabel(shownZone())}, not the master zone ({zoneLabel(zones.master)})"
		onclick={() => (open = !open)}
	>
		{zoneName()}
	</button>
	{#if open}
		<!-- Focusable, so a click on it where buttons take no focus keeps the focus here. -->
		<div class="popover t-popup" role="dialog" aria-label="Time zone" tabindex="-1">
			<ZoneList {index} onpick={picked} />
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
	/* A badge has no look of its own under the pointer, and this one is a button. */
	button.t-badge:hover {
		text-decoration: underline;
	}
	.popover {
		position: absolute;
		top: calc(100% + 6px);
		left: 0;
		z-index: 20;
		width: 260px;
		padding: 10px;
	}
</style>
