/**
 * The zones the view can show times in, for the chooser in the header.
 *
 * Every time shows in the master zone unless the view picks another, such as
 * a site's zone to check its business hours. A site's own zone is information
 * only: the local time there.
 */
import type { AnySelection } from './state.svelte.ts';
import { shownZone, spelledZone, zones } from './time.svelte.ts';
import type { TopologyIndex } from './topology.ts';

/** A zone the chooser offers. */
export interface ZoneChoice {
	/** An IANA name, such as `America/Chicago`. */
	zone: string;
	master: boolean;
	/** The selected site, by code, when the zone is its own; else null. */
	site: string | null;
}

/**
 * The zone of the selected site, or of the selected device's site.
 *
 * @param index - Topology index.
 * @param selection - What is selected.
 * @returns The site's code and zone, by its standard name; null if nothing
 *   selected has a zone the browser knows.
 */
export function siteZone(
	index: TopologyIndex,
	selection: AnySelection | null
): { site: string; zone: string } | null {
	const code =
		selection?.kind === 'site'
			? selection.id
			: selection?.kind === 'device'
				? index.devices.get(selection.id)?.site
				: undefined;
	const zone = code ? spelledZone(index.sites.get(code)?.time_zone) : null;
	return code && zone ? { site: code, zone } : null;
}

/**
 * The zones to offer, in order: the master zone, the selected site's if it
 * differs, then each other zone the sites use, by name.
 *
 * @param index - Topology index.
 * @param master - The master zone, by its standard name.
 * @param selection - What is selected.
 * @returns Each zone once, by its standard name.
 */
export function zoneChoices(
	index: TopologyIndex,
	master: string,
	selection: AnySelection | null
): ZoneChoice[] {
	const choices: ZoneChoice[] = [{ zone: master, master: true, site: null }];
	const selected = siteZone(index, selection);
	if (selected && selected.zone !== master) {
		choices.push({ zone: selected.zone, master: false, site: selected.site });
	}
	const taken = new Set(choices.map((c) => c.zone));
	const others = new Set(
		index.topology.sites.flatMap((s) => {
			const zone = spelledZone(s.time_zone);
			return zone && !taken.has(zone) ? [zone] : [];
		})
	);
	return [...choices, ...[...others].sort().map((zone) => ({ zone, master: false, site: null }))];
}

/**
 * The zone for the view to pick, from a link or the chooser.
 *
 * @param zone - A zone by its standard name, or null.
 * @returns The zone; null for the master zone, which the view shows unless it picks another.
 */
export function viewZone(zone: string | null): string | null {
	return zone === zones.master ? null : zone;
}

/**
 * Whether the view shows times in the master zone.
 *
 * @returns False while the view picks another zone.
 */
export function onMaster(): boolean {
	return shownZone() === zones.master;
}
