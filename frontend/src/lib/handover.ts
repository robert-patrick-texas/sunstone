/**
 * The shift handover as the report shows it: how long things lasted,
 * outages sorted into whole sites, circuits and other links, and single
 * devices, the handovers saved at shift changes and who signed for them,
 * overrides and rules made, withdrawn, or expired, and the message to post.
 */
import type { Handover, HandoverList, HandoverSummary, Outage, SignOff } from './api/handover.ts';
import type { Problem } from './api/analysis.ts';
import type { OverrideLine, RuleLine, Target } from './api/overrides.ts';
import { lagMembers } from './connections.ts';
import { describe, describeRule, lagId, matchText, named, targetName } from './overrides.svelte.ts';
import type { AnySelection } from './state.svelte.ts';
import { clock } from './time.svelte.ts';
import type { TopologyIndex } from './topology.ts';
import { DEFAULT_HANDOVER_H } from './url.ts';

/** Spans a handover can cover, in hours; the first is the default. */
export const SPANS = [DEFAULT_HANDOVER_H, 8] as const;

/**
 * A length of time, readably.
 *
 * @param ms - Milliseconds.
 * @returns For example "35 min", "1 h 05 min", "3 h".
 */
export function duration(ms: number): string {
	const minutes = Math.max(0, Math.round(ms / 60_000));
	if (minutes < 60) return `${minutes} min`;
	const [h, m] = [Math.floor(minutes / 60), minutes % 60];
	return m ? `${h} h ${String(m).padStart(2, '0')} min` : `${h} h`;
}

/**
 * How long an outage lasted, or has lasted so far.
 *
 * @param outage - The outage.
 * @param now - The time now, in milliseconds.
 * @returns For example "35 min", "1 h 05 min so far", or "since before history".
 */
export function lasted(outage: Outage, now: number): string {
	if (!outage.start) return outage.end ? 'since before history' : 'all day';
	const start = Date.parse(outage.start);
	if (!outage.end) return `${duration(now - start)} so far`;
	return duration(Date.parse(outage.end) - start);
}

/** Outages sorted the way a handover reads them. */
export interface OutageSections {
	/** More than one device at a site, with any links there. */
	sites: Outage[];
	/** Circuits and other links down on their own. */
	links: Outage[];
	/** One device on its own. */
	devices: Outage[];
}

/**
 * Sort outages into whole sites, links, and single devices, each latest first.
 *
 * @param outages - Outages, latest first.
 * @returns The three kinds.
 */
export function outageSections(outages: Outage[]): OutageSections {
	return {
		sites: outages.filter((o) => o.target.kind === 'site'),
		links: outages.filter((o) => o.target.kind === 'links'),
		devices: outages.filter((o) => o.target.kind === 'device')
	};
}

/**
 * Who is on a problem now, for its line in a handover.
 *
 * @param problem - The problem.
 * @returns For example "On it: Pat · carrier ticket 4411", "Planned",
 *   "Paged, no one on it yet", or "No one on it".
 */
export function standing(problem: Pick<Problem, 'ack' | 'planned' | 'paging'>): string {
	if (problem.ack)
		return `On it: ${problem.ack.by}${problem.ack.note ? ` · ${problem.ack.note}` : ''}`;
	if (problem.planned.length) return 'Planned';
	if (problem.paging && !problem.paging.stopped) return 'Paged, no one on it yet';
	return 'No one on it';
}

/**
 * A saved handover, to choose it from a list.
 *
 * @param saved - The saved handover.
 * @returns For example "Handed over 07:00 · 6 open, 1 note · Sam took over",
 *   or "… · not signed for".
 */
export function savedLabel(saved: HandoverSummary): string {
	const notes = saved.notes ? `, ${saved.notes} ${saved.notes === 1 ? 'note' : 'notes'}` : '';
	const taken = saved.signed ? `${saved.signed.by} took over` : 'not signed for';
	return `Handed over ${clock(saved.until)} · ${saved.problems} open${notes} · ${taken}`;
}

/**
 * The handover the shift on now took over with, while no one has signed for it.
 *
 * @param list - The saved handovers, or null before they come.
 * @returns Its summary, or null if it is signed for or was not saved.
 */
export function toSign(list: HandoverList | null): HandoverSummary | null {
	const current = list?.handovers.find((h) => h.id === list.current);
	return current && !current.signed ? current : null;
}

/**
 * Who took over with a handover.
 *
 * @param signed - Their sign-off.
 * @returns For example "Taken over by Sam at 07:12 · asked Pat about HOU".
 */
export function signedLine(signed: SignOff): string {
	return `Taken over by ${signed.by} at ${clock(signed.at)}${signed.note ? ` · ${signed.note}` : ''}`;
}

/**
 * A handover's message as it is copied, to post in chat or send by email.
 *
 * @param handover - The handover.
 * @param link - Where to open it in Sunstone.
 * @returns The subject, the text, and the link, with names as shown.
 */
export function messageText(handover: Pick<Handover, 'message'>, link: string): string {
	const { subject, text } = handover.message;
	return `${named(subject)}\n\n${named(text)}\n\nIn Sunstone: ${link}`;
}

/** An override made, withdrawn, or expired, as a handover lists it. */
export interface OverrideRow {
	/** What it is on, what it does, and its note: "bravo-iad-1 · Hidden from status · lab". */
	what: string;
	/** "Made by Pat", "Withdrawn by Sam", or "Expired". */
	event: string;
	/** What to select to show it; null for a port channel no longer in the topology. */
	target: AnySelection | null;
}

/**
 * An override's line in a handover.
 *
 * @param line - What happened to it, and when.
 * @param index - The topology, for a link's ends and a port channel's members.
 * @returns The line.
 */
export function overrideRow(line: OverrideLine, index: TopologyIndex | null): OverrideRow {
	const o = line.override;
	const said = describe(o);
	const event = {
		made: `Made by ${o.by}`,
		withdrawn: `Withdrawn${o.withdrawn ? ` by ${o.withdrawn.by}` : ''}`,
		expired: 'Expired'
	};
	return {
		// A rename's line names what was renamed by its name in the topology.
		what: [o.kind === 'rename' ? o.target.id : targetName(o.target, index), said, o.note]
			.filter(Boolean)
			.join(' · '),
		event: event[line.event],
		target: selectionOf(o.target, index)
	};
}

/**
 * A rule's line in a handover.
 *
 * @param line - What happened to it, and when.
 * @returns The line: "Daisy chains · Ignores *-acc-* · Port Gi1/0/48 on every
 *   device with role access · note"; nothing to select, as it is on many.
 */
export function ruleRow(line: RuleLine): OverrideRow {
	const r = line.rule;
	const event = {
		made: `Made by ${r.by}`,
		withdrawn: `Withdrawn${r.withdrawn ? ` by ${r.withdrawn.by}` : ''}`,
		expired: 'Expired'
	};
	return {
		what: [`Rule ${r.name}`, describeRule(r), matchText(r.match), r.note]
			.filter(Boolean)
			.join(' · '),
		event: event[line.event],
		target: null
	};
}

/**
 * What to select to show what an override is on.
 *
 * @param of - The target.
 * @param index - The topology, for a port channel's members.
 * @returns It; a port's device; a port channel's members; null for a port
 *   channel not in the topology.
 */
export function selectionOf(of: Target, index: TopologyIndex | null): AnySelection | null {
	switch (of.kind) {
		case 'port':
			return { kind: 'device', id: of.id };
		case 'link':
			return { kind: 'links', ids: [of.id] };
		case 'lag': {
			const lag = index?.topology.lags.find((g) => lagId(g) === of.id);
			if (!index || !lag) return null;
			return { kind: 'links', ids: lagMembers(index.topology, lag).map((l) => l.id) };
		}
		default:
			return { kind: of.kind, id: of.id };
	}
}
