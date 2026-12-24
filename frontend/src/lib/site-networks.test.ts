import { describe, expect, it } from 'vitest';
import type { Status } from './api/status.ts';
import { networksInTrouble, type NetworkHere } from './site-networks.ts';

const at = (name: string, status: Status, id: string | null = name): NetworkHere => ({
	name,
	id,
	depth: 1,
	here: { status, word: status, reason: '' }
});

describe('the networks in trouble at a site', () => {
	const text = (...networks: NetworkHere[]) => networksInTrouble(networks)?.text;

	it('are named, offline ones first', () => {
		expect(text(at('blue', 'degraded'), at('red-bravo', 'offline'))).toBe(
			'red-bravo offline · blue degraded'
		);
	});

	it('are counted after the first few, and all are in the full line', () => {
		const many = ['a', 'b', 'c', 'd', 'e'].map((n) => at(n, 'degraded'));
		expect(text(...many)).toBe('a, b, c, and 2 more degraded');
		expect(text(at('x', 'offline'), ...many)).toBe('x offline · a, b, and 3 more degraded');
		const all = networksInTrouble([at('x', 'offline'), ...many]);
		expect(all).toMatchObject({ worst: 'offline', whole: 'x offline · a, b, c, d, e degraded' });
		// However many are offline, one that is degraded is named too.
		const down = ['p', 'q', 'r', 's'].map((n) => at(n, 'offline'));
		expect(text(...down, at('a', 'degraded'), at('b', 'degraded'))).toBe(
			'p, q, and 2 more offline · a and 1 more degraded'
		);
	});

	it('are none when the named networks work, whatever the whole network does', () => {
		expect(text(at('blue', 'operational'), at('Enterprise', 'degraded', null))).toBeUndefined();
	});
});
