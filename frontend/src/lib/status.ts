/**
 * How network status is shown: a label, a color, and a mark for each state,
 * so color is never the only cue, and the caveat a working network can carry.
 */
import type { NetworkStatus, Status, StatusReport } from './api/status.ts';
import { named } from './overrides.svelte.ts';
import { HEALTH_COLOR, HEALTH_INK } from './theme.svelte.ts';

export const STATUS_LABEL: Record<Status, string> = {
	operational: 'Operational',
	degraded: 'Degraded',
	offline: 'Offline'
};

/** Each state in the terms of a device's health, whose colors it takes. */
const HEALTH = { operational: 'up', degraded: 'degraded', offline: 'down' } as const;

/**
 * A state's color, for a mark.
 *
 * @param status - The state.
 * @returns The color a device in that health has.
 */
export function statusColor(status: Status): string {
	return HEALTH_COLOR[HEALTH[status]];
}

/**
 * A state's color, for words.
 *
 * @param status - The state.
 * @returns The ink of the same health.
 */
export function statusInk(status: Status): string {
	return HEALTH_INK[HEALTH[status]];
}

export const STATUS_GLYPH: Record<Status, string> = {
	operational: '',
	degraded: '!',
	offline: '×'
};

/**
 * A network's status as one word: operational with an asterisk when what it
 * rides is degraded at its sites.
 *
 * @param network - The network's status.
 * @returns For example `Degraded`, or `Operational*`.
 */
export function statusWord(network: NetworkStatus): string {
	const caveat = network.status === 'operational' && network.caveats.length > 0;
	return `${STATUS_LABEL[network.status]}${caveat ? '*' : ''}`;
}

/**
 * A named network's status in a report.
 *
 * @param report - The report, or null without live state.
 * @param name - The network.
 * @returns Its status, or undefined.
 */
export function statusOf(report: StatusReport | null, name: string): NetworkStatus | undefined {
	return report?.networks.find((n) => n.network === name);
}

/**
 * The networks that need someone: not operational, or working over
 * something degraded; the whole network first.
 *
 * @param report - The report.
 * @returns Those networks, worst first.
 */
export function needing(report: StatusReport): NetworkStatus[] {
	const rank: Record<Status, number> = { offline: 0, degraded: 1, operational: 2 };
	return [report.whole, ...report.networks]
		.filter((n) => n.status !== 'operational' || n.caveats.length > 0)
		.sort((x, y) => rank[x.status] - rank[y.status] || (x.network === null ? -1 : 0));
}

/**
 * How many are in each state, worst first.
 *
 * @param list - Networks or resources.
 * @returns For example `2 offline, 9 degraded`; one that works over something
 *   degraded is `operational*`, as its own row says.
 */
export function statusCounts(list: { status: Status }[]): string {
	return (['offline', 'degraded', 'operational'] as const)
		.map((status) => ({ status, n: list.filter((x) => x.status === status).length }))
		.filter(({ n }) => n > 0)
		.map(({ status, n }) => `${n} ${status}${status === 'operational' ? '*' : ''}`)
		.join(', ');
}

/** A site's status in the whole network or in one named network. */
export interface SiteStatus {
	status: Status;
	/** For example `Degraded`, or `Operational*` when what the network rides is degraded there. */
	word: string;
	/** Why, the first reason given, or the caveat, with names as shown; empty when there is none. */
	reason: string;
}

/**
 * A site's status in a network: its own group's, if it is not operational;
 * else operational, with an asterisk when a caveat names the site.
 *
 * @param network - The network's status.
 * @param site - The site's code.
 * @returns Its status there.
 */
export function siteStatus(network: NetworkStatus, site: string): SiteStatus {
	const group = network.groups.find((g) => g.kind === 'site' && g.id === site);
	if (group) {
		return {
			status: group.status,
			word: STATUS_LABEL[group.status],
			reason: named(group.reasons[0] ?? '')
		};
	}
	// Caveats read `blue degraded at HOU: …`.
	const caveat = network.caveats.find(
		(c) => c.endsWith(` at ${site}`) || c.includes(` at ${site}:`)
	);
	return {
		status: 'operational',
		word: `${STATUS_LABEL.operational}${caveat ? '*' : ''}`,
		reason: named(caveat ?? '')
	};
}
