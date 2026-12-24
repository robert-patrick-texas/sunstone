/** The networks at a site: how each stands there, and in a line, which are in trouble. */
import type { StatusReport } from './api/status.ts';
import { layersOf } from './layers.ts';
import { siteStatus, statusOf, type SiteStatus } from './status.ts';
import type { TopologyIndex } from './topology.ts';

/** Most networks a line names before it counts the rest. */
const NAMED = 3;

/** A network at a site. */
export interface NetworkHere {
	name: string;
	/** Its name, to select it by; null for the whole network. */
	id: string | null;
	/** How deep it sits: over the circuits, over another, or deeper. */
	depth: number;
	/** How it stands at the site; null without live state. */
	here: SiteStatus | null;
}

/**
 * The networks at a site.
 *
 * @param index - Topology index.
 * @param status - Every network's status, or null without live state.
 * @param code - The site's code.
 * @returns With live state the whole network first, then each named network
 *   there; none at a site that no named network is at.
 */
export function networksHere(
	index: TopologyIndex,
	status: StatusReport | null,
	code: string
): NetworkHere[] {
	const { networksAt, slices } = layersOf(index);
	const names = networksAt.get(code) ?? [];
	const rows = names.map((name) => {
		const report = statusOf(status, name);
		return {
			name,
			id: name,
			depth: slices.get(name)?.depth ?? 0,
			here: report ? siteStatus(report, code) : null
		};
	});
	if (!status || !names.length) return rows;
	const whole = siteStatus(status.whole, code);
	return [{ name: status.whole.name, id: null, depth: 0, here: whole }, ...rows];
}

/** The named networks in trouble at a site, in a line, and every one of them. */
export interface NetworksInTrouble {
	worst: 'offline' | 'degraded';
	/** For example `red-bravo offline`, or `partners offline · black, blue, and 5 more degraded`. */
	text: string;
	/** The same with every name. */
	whole: string;
}

/**
 * Which named networks are offline or degraded at a site.
 *
 * @param networks - As {@link networksHere} gives them.
 * @returns Offline ones first; null when none is in trouble.
 */
export function networksInTrouble(networks: NetworkHere[]): NetworksInTrouble | null {
	const of = (status: 'offline' | 'degraded') =>
		networks.flatMap((n) => (n.id !== null && n.here?.status === status ? [n.name] : []));
	const [offline, degraded] = [of('offline'), of('degraded')];
	if (offline.length + degraded.length === 0) return null;
	/** Some names, and how many more; each kind keeps at least one name. */
	const say = (names: string[], most: number): string => {
		const more = names.length - most;
		if (more <= 0) return names.join(', ');
		return `${names.slice(0, most).join(', ')}${most > 1 ? ',' : ''} and ${more} more`;
	};
	const line = (first: number, second: number) =>
		[
			offline.length ? `${say(offline, first)} offline` : '',
			degraded.length ? `${say(degraded, second)} degraded` : ''
		]
			.filter(Boolean)
			.join(' · ');
	const first = degraded.length ? NAMED - 1 : NAMED;
	return {
		worst: offline.length ? 'offline' : 'degraded',
		text: line(first, Math.max(1, NAMED - offline.length)),
		whole: line(Infinity, Infinity)
	};
}
