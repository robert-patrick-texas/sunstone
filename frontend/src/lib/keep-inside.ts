/**
 * Keep a popup that is wider than the control it opens from inside what can show it: the
 * view, which cuts off what goes past its edge, or else the window.
 *
 * Use it as an attachment: `<div class="popover" {@attach keepInside}>`.
 */

/** Room between the popup and the edge, in pixels. */
const GAP = 8;

/**
 * How far to move a popup sideways, in pixels, so that it stays between two edges. Where
 * there is no room for all of it, its left end shows.
 */
export function shiftInside(
	popup: { left: number; right: number },
	edges: { left: number; right: number }
): number {
	const fromRight = Math.min(0, edges.right - GAP - popup.right);
	return Math.max(fromRight, edges.left + GAP - popup.left);
}

/** Place the popup when it opens, and again when the window changes its size. */
export function keepInside(popup: HTMLElement): () => void {
	const edges = popup.closest('.view') ?? document.documentElement;
	const place = (): void => {
		popup.style.translate = '';
		const shift = shiftInside(popup.getBoundingClientRect(), edges.getBoundingClientRect());
		popup.style.translate = `${shift}px`;
	};
	place();
	window.addEventListener('resize', place);
	return () => window.removeEventListener('resize', place);
}
