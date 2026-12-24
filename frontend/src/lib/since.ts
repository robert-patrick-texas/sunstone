/** Since when a problem has been there, in words. */
import type { Problem, ProblemSpan } from './api/analysis.ts';
import { duration } from './handover.ts';
import { clock } from './time.svelte.ts';

const HOUR_MS = 60 * 60_000;
// The present is rounded down to the last poll, so a day of history is a few seconds short of one.
const POLL_MS = 60_000;

/**
 * Since when a problem has been there.
 *
 * @param problem - The problem.
 * @param span - The moment shown, and how far back the source's history goes.
 * @returns For example `Since 09:19 · 2 h 11 min`; or `For more than 24 h`
 *   when it began before the history does, in whole hours so as never to say too much.
 */
export function sinceWhen(problem: Pick<Problem, 'began'>, span: ProblemSpan): string {
	const at = Date.parse(span.at);
	if (problem.began) {
		return `Since ${clock(problem.began)} · ${duration(at - Date.parse(problem.began))}`;
	}
	const known = at - Date.parse(span.since);
	const hours = Math.floor((known + POLL_MS) / HOUR_MS);
	return `For more than ${duration(hours > 0 ? hours * HOUR_MS : known)}`;
}
