<!--
@component
A site's local time, as a row of a list of facts. It is to the minute, so it
moves on at each minute.
-->
<script lang="ts">
	import { clock, zoneLabel, zoneName } from './time.svelte.ts';

	const { zone }: { zone: string } = $props();
	let now = $state(Date.now());

	$effect(() => {
		let timer: ReturnType<typeof setTimeout>;
		const tick = () => {
			const ms = Date.now();
			now = ms;
			timer = setTimeout(tick, 60_000 - (ms % 60_000));
		};
		tick();
		return () => clearTimeout(timer);
	});
</script>

<dt>Local time</dt>
<dd>
	{clock(new Date(now), zone)}
	{zoneName(new Date(now), zone)} <span>· {zoneLabel(zone)}</span>
</dd>

<style>
	dt,
	span {
		color: var(--ink-muted);
	}
	dd {
		margin: 0;
	}
</style>
