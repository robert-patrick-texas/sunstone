import { describe, expect, it } from 'vitest';
import type { Problem } from './api/analysis.ts';
import ProblemsPanel from './ProblemsPanel.svelte';
import type { StatusReport } from './api/status.ts';
import { layeredIndex, standing } from './test-fixture.ts';
import { wordsOf } from './test-render.ts';

const outage: Problem = {
	id: 'outage:a-wan-01',
	kind: 'outage',
	title: 'a-wan-01 down',
	detail: '',
	target: { kind: 'device', id: 'a-wan-01' },
	impact: null,
	lost: 0,
	exposed: 0,
	planned: [],
	ack: null,
	team: null,
	urgency: 'high',
	priority: 'high',
	paging: null,
	just_began: false,
	networks: []
};

describe('the problems list', () => {
	const span = { at: '2026-12-15T16:30:00Z', since: '2026-12-14T16:30:00Z', wrong: {} };
	const words = (problem: Partial<Problem> = {}, status: StatusReport | null = null) =>
		wordsOf(ProblemsPanel, {
			index: layeredIndex(),
			problems: [{ ...outage, ...problem }],
			span,
			windows: [],
			oncall: null,
			status
		});

	it('keeps a space between High and the name beside it', () => {
		expect(words()).toContainEqual(expect.stringContaining('× High a-wan-01 down'));
	});

	it('says since when each has been there, and that no one has it', () => {
		const line = (problem: Partial<Problem>) => words(problem).join(' ');
		expect(line({ began: null })).toContain('For more than 24 h · No one on it');
		expect(line({ began: '2026-12-15T16:05:00Z' })).toMatch(
			/Since (\w{3} )?11:05 · 25 min · No one on it/
		);
		const ack = { problem: outage.id, note: 'ticket 4411', by: 'Pat', at: span.at };
		const taken = line({ ack });
		expect(taken).toContain('On it: Pat · ticket 4411');
		expect(taken).not.toContain('No one on it');
	});

	it('puts what the problems do after them, counted by how bad', () => {
		const all = words(
			{},
			{
				at: span.at,
				whole: standing(null, { status: 'degraded' }),
				networks: [
					standing('black', { status: 'degraded' }),
					standing('blue', { caveats: ['black degraded at C'] }),
					standing('grey', { status: 'offline' })
				],
				resources: []
			}
		);
		const problem = all.findIndex((l) => l.includes('a-wan-01 down'));
		const networks = all.indexOf('Networks (4): 1 offline, 2 degraded, 1 operational*');
		expect(problem).toBeGreaterThan(-1);
		expect(networks).toBeGreaterThan(problem);
		expect(all.findIndex((l) => l.includes('grey offline'))).toBeGreaterThan(networks);
	});
});
