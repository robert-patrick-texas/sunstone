import { describe, expect, it } from 'vitest';
import type { RiskReport } from './api/risks.ts';
import LayerDetails from './LayerDetails.svelte';
import { layeredIndex } from './test-fixture.ts';
import { wordsOf } from './test-render.ts';

const RISKS: RiskReport = {
	at: null,
	networks: [
		{
			network: 'blue',
			tunnels: 1,
			more: 0,
			risks: [
				{
					items: [{ kind: 'device', id: 'a-core-01' }],
					tunnels: ['BLUE-A-C'],
					sites: [],
					new: true
				}
			]
		}
	]
};

describe('shared risk', () => {
	it('keeps a space between New and the name beside it', () => {
		const index = layeredIndex();
		for (const selection of [
			{ kind: 'network', id: 'blue' },
			{ kind: 'tunnel', id: 'BLUE-A-C' }
		] as const) {
			const words = wordsOf(LayerDetails, { index, selection, live: null, risks: RISKS });
			expect(words, selection.kind).toContain('New a-core-01');
		}
	});
});
