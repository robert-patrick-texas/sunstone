/** Since when a problem has been there, or a device or link has been wrong, in words. */
import type { Onset, ProblemSpan } from './api/analysis.ts';
import { duration } from './handover.ts';
import { clock } from './time.svelte.ts';

const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
// The present is rounded down to the last poll, so a day of history is a few seconds short of one.
const POLL_MS = 60_000;

/**
 * Since when a problem has been there.
 *
 * @param problem - The problem, or a device's or link's onset.
 * @param span - The moment shown, and how far back the source's history goes.
 * @returns For example `Since 09:19 · 2 h 11 min`; `Just began` when no event
 *   says when yet; or `For more than 24 h` when it began before the history
 *   does, in whole hours, or whole minutes, so as never to say too much.
 */
export function sinceWhen(problem: Onset, span: Omit<ProblemSpan, 'wrong'>): string {
	const at = Date.parse(span.at);
	if (problem.began) {
		return `Since ${clock(problem.began)} · ${duration(at - Date.parse(problem.began))}`;
	}
	if (problem.just_began) return 'Just began';
	const known = at - Date.parse(span.since);
	const hours = Math.floor((known + POLL_MS) / HOUR_MS);
	const whole = hours > 0 ? hours * HOUR_MS : Math.floor(known / MINUTE_MS) * MINUTE_MS;
	return whole > 0 ? `For more than ${duration(whole)}` : 'Since before the history';
}

/**
 * Since when a device or a link has not been as it should be.
 *
 * @param name - The device's name, or the link's id.
 * @param span - The moment shown; null before the first problems are fetched.
 * @returns As {@link sinceWhen}; null for one that is as it should be, or whose
 *   start no one can know.
 */
export function wrongSince(name: string, span: ProblemSpan | null): string | null {
	const onset = span?.wrong[name];
	return span && onset ? sinceWhen(onset, span) : null;
}
