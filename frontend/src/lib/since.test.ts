import { describe, expect, it } from 'vitest';
import { sinceWhen } from './since.ts';

describe('sinceWhen', () => {
	const day = { at: '2026-12-15T16:30:00Z', since: '2026-12-14T16:30:07Z' };
	// The day of a clock time shows only when it is not today, which the test's clock decides.
	const said = (began: string | null, span = day) => sinceWhen({ began }, span);

	it('gives the time a problem began, and how long ago that is', () => {
		expect(said('2026-12-15T14:19:00Z')).toMatch(/^Since (\w{3} )?09:19 · 2 h 11 min$/);
		expect(said('2026-12-15T16:25:00Z')).toMatch(/^Since (\w{3} )?11:25 · 5 min$/);
	});

	it('says how far history goes back for one that began before it', () => {
		expect(said(null)).toBe('For more than 24 h');
	});

	it('claims no more than the history of a replayed moment', () => {
		const replayed = (at: string) => said(null, { at, since: '2026-12-14T16:30:07Z' });
		expect(replayed('2026-12-14T21:15:00Z')).toBe('For more than 4 h');
		expect(replayed('2026-12-14T17:05:00Z')).toBe('For more than 35 min');
	});
});
