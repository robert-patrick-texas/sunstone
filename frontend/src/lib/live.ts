/**
 * What live state means for each device, link, and site on the map.
 *
 * Sources report devices and interfaces; links get their state from the
 * interfaces at their two ends, so a link has data if either end is
 * monitored. Missing data is never zero: a device or link the source does not
 * watch is "not monitored", and one it watches without a fresh reading has
 * "no data". Both are drawn differently from any measured value.
 */
import type { Link } from './api/topology.ts';
import type { DeviceState, InterfaceState, NetworkState } from './api/state.ts';
import { deviceEnds } from './topology.ts';

/** Loss at or above this, from any position, marks a device degraded. */
export const DEGRADED_LOSS_PCT = 1;
/** Utilization at or above these is high, then critical. */
export const HIGH_PCT = 80;
export const CRITICAL_PCT = 95;

export type DeviceHealth = 'up' | 'degraded' | 'down' | 'nodata' | 'unmonitored';

export const HEALTH_LABEL: Record<DeviceHealth, string> = {
	up: 'Up',
	degraded: 'Packet loss',
	down: 'Down',
	nodata: 'No recent data',
	unmonitored: 'Not monitored'
};
export type LinkHealth = 'ok' | 'down' | 'nodata' | 'unmonitored';
/** For several links drawn as one: `partial` when some, but not all, are down. */
export type BundleHealth = LinkHealth | 'partial';

export interface LiveIndex {
	state: NetworkState;
	devices: Map<string, DeviceState>;
	interfaces: Map<string, InterfaceState>;
	/** Tunnels the source reports, by name or `FABRIC:a~b`. */
	tunnels: Map<string, NetworkState['tunnels'][number]>;
	/** Devices watched by ping alone, whose ports give no readings. */
	pingOnly: Set<string>;
}

/** A tunnel's health: one the source does not report is not known. */
export type TunnelHealth = 'up' | 'down' | 'unknown';

/**
 * Several tunnels drawn as one edge or arc: down when all are, partly down
 * when some are.
 *
 * @param live - Live index.
 * @param ids - The tunnels, by name or `FABRIC:a~b`.
 * @returns Their health together, `partial` when only some are down.
 */
export function tunnelsLive(live: LiveIndex, ids: string[]): TunnelHealth | 'partial' {
	const known = ids.flatMap((id) => live.tunnels.get(id) ?? []);
	if (known.length === 0) return 'unknown';
	const down = known.filter((t) => t.status === 'down').length;
	return down === 0 ? 'up' : down === known.length ? 'down' : 'partial';
}

export interface LinkLive {
	health: LinkHealth;
	/** Percent load from the link's A end toward B, and back; null when unknown. */
	aToB: number | null;
	bToA: number | null;
	/** The busier direction. */
	utilPct: number | null;
}

const key = (device: string, ifname: string) => `${device}\u0000${ifname}`;

/**
 * Build lookups for a snapshot.
 *
 * @param state - Snapshot from the API.
 * @param pingOnly - The devices watched by ping alone.
 * @returns The index.
 */
export function indexState(state: NetworkState, pingOnly: Iterable<string> = []): LiveIndex {
	return {
		state,
		devices: new Map(state.devices.map((d) => [d.device, d])),
		interfaces: new Map(state.interfaces.map((i) => [key(i.device, i.interface), i])),
		tunnels: new Map(state.tunnels.map((t) => [t.tunnel, t])),
		pingOnly: new Set(pingOnly)
	};
}

/**
 * A device's health.
 *
 * @param live - Live index.
 * @param device - Device name.
 * @returns `nodata` for a stale reading, whatever it said; else down, degraded
 *   (loss from some position), or up; `unmonitored` if the source has no record.
 */
export function deviceHealth(live: LiveIndex, device: string): DeviceHealth {
	const d = live.devices.get(device);
	if (!d) return 'unmonitored';
	if (d.stale) return 'nodata';
	if (d.status === 'down') return 'down';
	const lossy = d.reachability.some((r) => (r.loss_pct ?? 0) >= DEGRADED_LOSS_PCT);
	return lossy ? 'degraded' : 'up';
}

/**
 * A link's state, from whichever of its ends report it.
 *
 * @param live - Live index.
 * @param link - The link.
 * @returns Health and load in each direction; `unmonitored` with no reading
 *   where only ping watches the devices that answer.
 */
export function linkLive(live: LiveIndex, link: Link): LinkLive {
	// A link into a transport or to an external node is seen from its A end only.
	const ends = deviceEnds(link).map((e) => ({
		device: live.devices.get(e.device),
		reading: live.interfaces.get(key(e.device, e.interface))
	}));
	const [a, b] = ends as [(typeof ends)[0], (typeof ends)[0] | undefined];
	const unknown = { aToB: null, bToA: null, utilPct: null };
	if (!a.device && !b?.device) return { health: 'unmonitored', ...unknown };
	const fresh = (r: InterfaceState | undefined) => (r && !r.stale ? r : undefined);
	const ra = fresh(a.reading);
	const rb = fresh(b?.reading);
	const deviceDown = ends.some((e) => e.device && !e.device.stale && e.device.status === 'down');
	if (deviceDown || ra?.oper === 'down' || rb?.oper === 'down') {
		return { health: 'down', ...unknown };
	}
	const aToB = ra?.out_pct ?? rb?.in_pct ?? null;
	const bToA = ra?.in_pct ?? rb?.out_pct ?? null;
	if (aToB === null && bToA === null) {
		// A device watched by ping alone gives no port readings: none is missing.
		const polled = ends.some((e) => e.device && !live.pingOnly.has(e.device.device));
		return { health: polled ? 'nodata' : 'unmonitored', ...unknown };
	}
	return { health: 'ok', aToB, bToA, utilPct: Math.max(aToB ?? 0, bToA ?? 0) };
}

/** A link's state in a word, with the color of a device's health and a mark. */
export interface LinkSays {
	health: DeviceHealth;
	/** In place of the health's own mark, for a load that is high. */
	glyph?: string;
	label: string;
}

/**
 * What a link's state says: whether it is up, and whether its load is high.
 *
 * @param state - The link's state.
 * @returns For example `Up`, `Busy, 80% or more`, or `No recent data`.
 */
export function linkSays({ health, utilPct }: LinkLive): LinkSays {
	if (health !== 'ok') return { health, label: HEALTH_LABEL[health] };
	const pct = utilPct ?? 0;
	if (pct >= CRITICAL_PCT) {
		return { health: 'down', glyph: '%', label: `Congested, ${CRITICAL_PCT}% or more` };
	}
	if (pct >= HIGH_PCT)
		return { health: 'degraded', glyph: '%', label: `Busy, ${HIGH_PCT}% or more` };
	return { health: 'up', label: HEALTH_LABEL.up };
}

/** How bad each health is, worst first, for lists that start with trouble. */
const WORST: DeviceHealth[] = ['down', 'degraded', 'nodata', 'up', 'unmonitored'];

/**
 * Compare two healths, worst first.
 *
 * @param a - One health.
 * @param b - The other.
 * @returns Negative when `a` is worse.
 */
export function byWorst(a: DeviceHealth, b: DeviceHealth): number {
	return WORST.indexOf(a) - WORST.indexOf(b);
}

/**
 * The state of several links drawn as one line (a LAG, or a site pair).
 *
 * @param links - Each link's state.
 * @returns Partial when only some are down; the highest known load.
 */
export function bundleLive(links: LinkLive[]): { health: BundleHealth; utilPct: number | null } {
	const known = links.filter((l) => l.utilPct !== null).map((l) => l.utilPct ?? 0);
	const utilPct = known.length ? Math.max(...known) : null;
	const down = links.filter((l) => l.health === 'down').length;
	if (down && down === links.length) return { health: 'down', utilPct: null };
	if (down) return { health: 'partial', utilPct };
	if (known.length) return { health: 'ok', utilPct };
	const health = links.some((l) => l.health === 'nodata') ? 'nodata' : 'unmonitored';
	return { health, utilPct: null };
}

const SEVERITY: DeviceHealth[] = ['unmonitored', 'up', 'nodata', 'degraded', 'down'];

/**
 * How a group of devices (a site) is doing: its worst health and the counts.
 *
 * @param live - Live index.
 * @param devices - Device names.
 * @returns The worst health and how many devices have each.
 */
export function groupHealth(
	live: LiveIndex,
	devices: string[]
): { health: DeviceHealth; counts: Record<DeviceHealth, number> } {
	const counts: Record<DeviceHealth, number> = {
		up: 0,
		degraded: 0,
		down: 0,
		nodata: 0,
		unmonitored: 0
	};
	for (const device of devices) counts[deviceHealth(live, device)]++;
	const health = [...SEVERITY].reverse().find((h) => counts[h] > 0) ?? 'unmonitored';
	return { health, counts };
}
