import { describe, expect, it } from 'vitest';
import { shiftInside } from './keep-inside.ts';

const edges = { left: 330, right: 890 };

describe('shiftInside', () => {
	it('leaves a popup that fits where it is', () => {
		expect(shiftInside({ left: 400, right: 740 }, edges)).toBe(0);
	});

	it('moves one that goes past an edge back inside, with a gap', () => {
		expect(shiftInside({ left: 200, right: 540 }, edges)).toBe(138);
		expect(shiftInside({ left: 700, right: 1040 }, edges)).toBe(-158);
	});

	it('shows the left end of one that is wider than the room', () => {
		expect(shiftInside({ left: 300, right: 1000 }, edges)).toBe(38);
	});
});
