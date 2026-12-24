<!--
@component
What the header has no room for in its one row, and no one needs in sight all
the time: the lists of maintenance and of who is on call, the link to what is
on screen, the wall display, the zone times show in, and the keys. Each says
its key. Escape, a click elsewhere, or moving the focus away closes it.
-->
<script lang="ts">
	import { COMMANDS, type CommandId } from './commands.ts';
	import { keepInside } from './keep-inside.ts';
	import { ui } from './state.svelte.ts';
	import { shownZone, zoneLabel, zoneName } from './time.svelte.ts';
	import type { TopologyIndex } from './topology.ts';
	import ZoneList from './ZoneList.svelte';
	import { onMaster } from './zones.ts';

	const {
		index,
		coming,
		oncommand
	}: {
		index: TopologyIndex | null;
		/** Maintenance windows open now or coming up. */
		coming: number;
		oncommand: (id: CommandId) => void;
	} = $props();

	let root: HTMLDivElement;
	let toggle: HTMLButtonElement;
	let open = $state(false);
	let zonesOpen = $state(false);

	/** Put the focus on the button. */
	export function focus(): void {
		toggle.focus();
	}

	/** Close, with the focus back on the button: what was pressed goes away. */
	function close(): void {
		toggle.focus();
		open = false;
	}

	function run(id: CommandId): void {
		close();
		oncommand(id);
	}

	function onWindowClick(e: MouseEvent): void {
		if (open && e.target instanceof Node && !root.contains(e.target)) open = false;
	}

	// Before the page's keys, so Escape closes the menu and clears nothing else.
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

{#snippet item(id: CommandId, label: string, title: string, showing?: boolean)}
	{const key = $derived(COMMANDS.find((c) => c.id === id)?.keys[0])}
	<li>
		<button aria-pressed={showing} {title} onclick={() => run(id)}>
			{label}{#if key}<kbd aria-hidden="true">{key}</kbd>{/if}
		</button>
	</li>
{/snippet}

<div class="menu" bind:this={root} onfocusout={onFocusOut}>
	<button
		bind:this={toggle}
		aria-expanded={open}
		title="Maintenance, on call, the link, the wall display, the time zone, and the keys"
		onclick={() => {
			open = !open;
			zonesOpen = false;
		}}
	>
		More
	</button>
	{#if open}
		<!-- Focusable, so a click on it where buttons take no focus keeps the focus here. -->
		<div class="popover t-popup" role="dialog" aria-label="More" tabindex="-1" {@attach keepInside}>
			<ul>
				{@render item(
					'maintenance',
					`Maintenance${coming ? ` ${coming}` : ''}`,
					'Show or hide maintenance windows',
					ui.problemsOpen && ui.sideTab === 'maintenance'
				)}
				{@render item(
					'oncall',
					'On call',
					'Show or hide who is on call',
					ui.problemsOpen && ui.sideTab === 'oncall'
				)}
				{@render item('copy-link', 'Copy link', 'Copy a link that shows someone else exactly this')}
				{@render item('wall', 'Wall display', 'Full-screen display for a NOC wall')}
				{#if index}
					<li>
						<button
							aria-expanded={zonesOpen}
							title="Times in {zoneLabel(shownZone())}, {onMaster()
								? 'the master zone'
								: 'not the master zone'}"
							onclick={() => (zonesOpen = !zonesOpen)}
						>
							Time zone: {zoneName()}
						</button>
						{#if zonesOpen}
							<div class="zones" role="group" aria-label="Time zone">
								<ZoneList {index} onpick={close} />
							</div>
						{/if}
					</li>
				{/if}
				{@render item('help', 'Keyboard shortcuts', 'Every key, and what it does')}
			</ul>
		</div>
	{/if}
</div>

<style>
	.menu {
		position: relative;
	}
	.popover {
		position: absolute;
		top: calc(100% + 6px);
		right: 0;
		z-index: 20;
		width: 260px;
		padding: 6px;
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	li > button {
		display: flex;
		justify-content: space-between;
		align-items: center;
		width: 100%;
		border-color: transparent;
		text-align: left;
		white-space: nowrap;
	}
	li > button[aria-pressed='true'] {
		color: var(--ink);
		background: var(--fill-selected);
		border-color: var(--action);
	}
	.zones {
		margin: 4px 0;
		padding: 6px 4px;
		border-block: 1px solid var(--border);
	}
</style>
