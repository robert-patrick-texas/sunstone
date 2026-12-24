/**
 * Maintenance windows as the UI shows them: whether each is open, coming
 * up, or over, which of them name a given device, site, or link, and how
 * to describe them.
 */
import type { Window } from './api/operations.ts';
import { named, shown } from './overrides.svelte.ts';
import type { Selection } from './state.svelte.ts';
import { clock } from './time.svelte.ts';
import { deviceEnds, linkName, siteOf, type TopologyIndex } from './topology.ts';

export type Phase = 'open' | 'upcoming' | 'ended';

/**
 * Where a window is in time.
 *
 * @param window - The window.
 * @param now - The moment, in milliseconds.
 * @returns Open, upcoming, or ended.
 */
export function phaseOf(window: Window, now: number): Phase {
	if (now < Date.parse(window.start)) return 'upcoming';
	return now < Date.parse(window.end) ? 'open' : 'ended';
}

/**
 * The windows that work on something: a device directly or through its
 * site, a site or any of its devices, or links or a device at their ends.
 *
 * @param index - Topology index.
 * @param windows - Every window.
 * @param item - The device, site, or links.
 * @returns The windows naming it, earliest first.
 */
export function windowsFor(index: TopologyIndex, windows: Window[], item: Selection): Window[] {
	const devices = new Set<string>();
	const sites = new Set<string>();
	const links = new Set<string>();
	if (item.kind === 'device') {
		devices.add(item.id);
		sites.add(siteOf(index, item.id));
	} else if (item.kind === 'site') {
		sites.add(item.id);
		for (const d of index.devicesBySite.get(item.id) ?? []) devices.add(d.name);
	} else {
		for (const id of item.ids) {
			links.add(id);
			const link = index.links.get(id);
			if (link) for (const e of deviceEnds(link)) devices.add(e.device);
		}
	}
	return windows.filter((w) =>
		w.targets.some((t) =>
			t.kind === 'device'
				? devices.has(t.id)
				: t.kind === 'site'
					? sites.has(t.id)
					: t.ids.some((id) => links.has(id))
		)
	);
}

/**
 * A short name for something a window works on.
 *
 * @param index - Topology index.
 * @param target - A device, site, or links.
 * @returns The device, the site with "(whole site)", or the link or link
 *   count, with devices and external nodes by the names they are shown by.
 */
export function targetName(index: TopologyIndex, target: Selection): string {
	if (target.kind === 'device') return shown(target.id);
	if (target.kind === 'site') return `${target.id} (whole site)`;
	const links = target.ids.flatMap((id) => index.links.get(id) ?? []);
	return links.length === 1 && links[0] ? named(linkName(links[0])) : `${links.length} links`;
}

/**
 * When a window runs, briefly.
 *
 * @param window - The window.
 * @returns For example `14:00 – 16:00`, with weekdays for other days.
 */
export function span(window: Window): string {
	return `${clock(window.start)} – ${clock(window.end)}`;
}

/**
 * The planned work open on something, to say beside its state. At a site
 * where devices are in trouble, only work that accounts for one of them, and
 * for how many: something else may be wrong with the rest.
 *
 * @param index - Topology index.
 * @param windows - The windows.
 * @param item - A site, or links.
 * @param at - The moment, in milliseconds.
 * @param trouble - The site's devices that are not as they should be.
 * @returns For example `Planned: Power work`, or `Planned for 1 of 3: Line card`;
 *   null with none.
 */
export function plannedHere(
	index: TopologyIndex,
	windows: Window[],
	item: Selection,
	at: number,
	trouble: string[] = []
): string | null {
	const covers = (w: Window, device: string) =>
		w.targets.some(
			(t) =>
				(t.kind === 'device' && t.id === device) ||
				(t.kind === 'site' && t.id === siteOf(index, device))
		);
	const open = windowsFor(index, windows, item).filter(
		(w) => phaseOf(w, at) === 'open' && (!trouble.length || trouble.some((d) => covers(w, d)))
	);
	if (!open.length) return null;
	const covered = trouble.filter((d) => open.some((w) => covers(w, d))).length;
	const what =
		covered === trouble.length ? 'Planned' : `Planned for ${covered} of ${trouble.length}`;
	return `${what}: ${open.map((w) => w.title).join(', ')}`;
}
