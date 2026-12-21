<!--
@component
Where a site is: its region, and its position with where that comes from
(its own coordinates, or approximate, from its address), or that it needs a
location; each with "Locked here" where a lock keeps it. When a service that
finds positions online is on, Find position opens a form filled from the
site's address. Use on a match locks the site's latitude and longitude to it,
as two overrides made together, with a note that names the service.
-->
<script module lang="ts">
	import { makeOverrides } from './api/overrides.ts';
	import type { Site } from './api/topology.ts';
	import {
		fetchServices,
		findPosition,
		type Address,
		type GeocodeMatch,
		type Geocoded
	} from './api/geocoding.ts';
	import { reloadOverrides, target } from './overrides.svelte.ts';

	/** The address fields, in the order the form asks them, with their labels. */
	const FIELDS = [
		['address1', 'Address'],
		['address2', 'Address line 2'],
		['city', 'City'],
		['state', 'State'],
		['postal_code', 'Postal code'],
		['country', 'Country']
	] as const;
	type Field = (typeof FIELDS)[number][0];
	export type AddressForm = Record<Field, string>;

	/** Each service, as people know it. */
	export const SERVICE_NAME: Record<Geocoded['service'], string> = {
		census: 'the US Census Bureau',
		nominatim: 'Nominatim'
	};

	/** A latitude and longitude, to four places: "32.8000, -96.8000". */
	function coordinatesText(p: { latitude: number; longitude: number }): string {
		return `${p.latitude.toFixed(4)}, ${p.longitude.toFixed(4)}`;
	}

	/**
	 * A site's position, as the details show it.
	 *
	 * @param site - The site.
	 * @returns Its latitude and longitude, or "Needs location" when it has no position.
	 */
	export function positionText(site: Site): string {
		return site.position ? coordinatesText(site.position) : 'Needs location';
	}

	/**
	 * Where a site's position comes from, when not from its own coordinates.
	 *
	 * @param site - The site.
	 * @returns "Approximate: from ZIP 75201", "Approximate: from Austin, TX", or
	 *   "Approximate: from TX"; null for its own coordinates, or no position.
	 */
	export function sourceText(site: Site): string | null {
		const p = site.position;
		if (!p || p.source === 'coordinates') return null;
		return `Approximate: from ${p.source === 'postal_code' ? 'ZIP ' : ''}${p.detail ?? ''}`;
	}

	/**
	 * A site's address, to start the form from.
	 *
	 * @param site - The site.
	 * @returns Each address field as text, empty where the site has none.
	 */
	export function addressOf(site: Site): AddressForm {
		return Object.fromEntries(FIELDS.map(([f]) => [f, site[f] ?? ''])) as AddressForm;
	}

	/**
	 * The address to ask for, from the form.
	 *
	 * @param form - The form's fields.
	 * @returns Each field trimmed, null where it is blank.
	 */
	export function asked(form: AddressForm): Address {
		return Object.fromEntries(FIELDS.map(([f]) => [f, form[f].trim() || null])) as Address;
	}

	/**
	 * The note on the locks a match makes: which service found it, and the
	 * credit the service asks for.
	 *
	 * @param found - What the service found.
	 * @param match - The match used.
	 * @returns For example "Found by Nominatim: Austin, Texas · © OpenStreetMap contributors".
	 */
	export function noteFor(found: Geocoded, match: GeocodeMatch): string {
		const note = `Found by ${SERVICE_NAME[found.service]}: ${match.address}`;
		return found.credit ? `${note} · ${found.credit}` : note;
	}

	/**
	 * Lock a site's latitude and longitude to a match, both in one request,
	 * then fetch the overrides, and with them the topology, again. A site
	 * with no coordinates takes the two only together.
	 *
	 * @param code - The site's code.
	 * @param found - What the service found.
	 * @param match - The match to use.
	 * @param by - Who uses it.
	 * @throws Error with the API's reason when it refuses the locks.
	 */
	export async function usePosition(
		code: string,
		found: Geocoded,
		match: GeocodeMatch,
		by: string
	): Promise<void> {
		const note = noteFor(found, match);
		await makeOverrides(
			(['latitude', 'longitude'] as const).map((key) => ({
				target: target('site', code),
				kind: 'lock',
				key,
				value: String(match[key]),
				note,
				by,
				expires: null
			}))
		);
		await reloadOverrides();
	}

	let services: Promise<boolean> | null = null;

	/** Whether any service finds positions online: asked once a page, and again after a failure. */
	function anyService(): Promise<boolean> {
		services ??= fetchServices().then(
			(s) => s.census || s.nominatim,
			() => {
				services = null;
				return false;
			}
		);
		return services;
	}
</script>

<script lang="ts">
	import { onMount } from 'svelte';
	import { NEEDS_LOCATION_COLOR } from './theme.ts';
	import { locked } from './OverridesFor.svelte';
	import { rememberName, ui } from './state.svelte.ts';

	const { site }: { site: Site } = $props();

	const of = $derived(target('site', site.code));
	const source = $derived(sourceText(site));
	let online = $state(false);
	/** The form open, on the site it was opened on, so it closes when the details show another. */
	let open = $state<{
		code: string;
		address: AddressForm;
		found: Geocoded | null;
		problem: string | null;
	} | null>(null);
	const here = $derived(open?.code === site.code ? open : null);
	let busy = $state(false);

	onMount(() => {
		void anyService().then((on) => (online = on));
	});

	function start(): void {
		open = { code: site.code, address: addressOf(site), found: null, problem: null };
	}

	// Each keeps the form it began on: the details can show another site meanwhile.
	async function find(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		const form = here;
		if (!form) return;
		busy = true;
		form.problem = null;
		form.found = null;
		try {
			form.found = await findPosition(asked(form.address));
		} catch (err) {
			form.problem = `Could not find a position: ${err instanceof Error ? err.message : err}`;
		} finally {
			busy = false;
		}
	}

	async function use(found: Geocoded, match: GeocodeMatch): Promise<void> {
		const form = here;
		if (!form) return;
		const by = ui.person.trim();
		if (!by) {
			form.problem = 'Give your name first';
			return;
		}
		rememberName(by);
		busy = true;
		form.problem = null;
		try {
			await usePosition(form.code, found, match, by);
			if (open === form) open = null;
		} catch (err) {
			form.problem = `Could not use it: ${err instanceof Error ? err.message : err}`;
		} finally {
			busy = false;
		}
	}
</script>

<p class="muted">
	{site.region ?? 'No region'} ·
	<span style:color={site.position ? null : NEEDS_LOCATION_COLOR}>{positionText(site)}</span>
	{#if source}· {source}{/if}
	{@render locked(of, 'region', 'Region')}
	{@render locked(of, 'latitude', 'Latitude')}
	{@render locked(of, 'longitude', 'Longitude')}
</p>
{#if here}
	<form onsubmit={find} aria-label="Find position of {site.code}">
		{#each FIELDS as [field, label] (field)}
			<label>
				{label}
				<input bind:value={here.address[field]} maxlength="200" />
			</label>
		{/each}
		<p class="actions">
			<button type="submit" disabled={busy}>Find</button>
			<button type="button" onclick={() => (open = null)}>Cancel</button>
		</p>
		{#if here.found}
			{const found = $derived(here.found)}
			<p class="muted">
				From {SERVICE_NAME[found.service]}{#if found.credit}{' '}<span class="credit">
						· {found.credit}
					</span>{/if}
			</p>
			{#if found.matches.length}
				<ol aria-label="Matches">
					{#each found.matches as match, i (i)}
						<li>
							<span>
								{match.address}
								<span class="muted">{coordinatesText(match)}</span>
							</span>
							<button
								type="button"
								disabled={busy}
								aria-label="Use {match.address}"
								onclick={() => use(found, match)}
							>
								Use
							</button>
						</li>
					{/each}
				</ol>
				<label>
					Your name
					<input bind:value={ui.person} maxlength="64" autocomplete="name" />
				</label>
			{:else}
				<p>No match</p>
			{/if}
		{/if}
		{#if here.problem}<p class="error" role="alert">{here.problem}</p>{/if}
	</form>
{:else if online}
	<p class="actions"><button onclick={start}>Find position…</button></p>
{/if}

<style>
	/* As the details panel's own lines, lists, and forms. */
	p {
		margin: 4px 0;
	}
	.muted {
		color: var(--muted);
	}
	form {
		display: flex;
		flex-direction: column;
		gap: 8px;
		margin: 8px 0;
	}
	label {
		display: flex;
		flex-direction: column;
		gap: 2px;
		color: var(--muted);
		font-size: 12px;
	}
	input {
		font: inherit;
		font-size: 13px;
		color: var(--text);
		background: var(--bg);
		border: 1px solid var(--border);
		border-radius: 4px;
		padding: 4px 6px;
	}
	ol {
		display: flex;
		flex-direction: column;
		gap: 6px;
		margin: 0;
		padding: 0;
		list-style: none;
	}
	li {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
	}
	.credit {
		font-size: 12px;
	}
	.error {
		color: var(--down);
		font-size: 12px;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin: 10px 0;
	}
	.actions button {
		white-space: nowrap;
	}
</style>
