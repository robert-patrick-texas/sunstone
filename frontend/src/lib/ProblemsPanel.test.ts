import { describe, expect, it } from 'vitest';
import type { Problem } from './api/analysis.ts';
import ProblemsPanel from './ProblemsPanel.svelte';
import { fixtureIndex } from './test-fixture.ts';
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
	networks: []
};

describe('the problems list', () => {
	it('keeps a space between High and the name beside it', () => {
		const words = wordsOf(ProblemsPanel, {
			index: fixtureIndex(),
			problems: [outage],
			windows: [],
			oncall: null
		});
		expect(words).toContain('× High a-wan-01 down');
	});
});
