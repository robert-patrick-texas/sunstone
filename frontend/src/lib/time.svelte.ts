/**
 * Times as people read them: every moment in one zone, the same for everybody.
 *
 * The server keeps and sends every moment in UTC. The page shows each one in
 * the zone shown: the master zone, the server's `time_zone` setting, unless
 * the view picks another, such as a site's zone to see its local time. The
 * browser's own zone is never used, so two people who name a time mean the
 * same moment. A time typed into a form is read in the zone shown.
 *
 * Times are written on the 24-hour clock: `14:05`, `Mon 23:40`.
 */

/** The master zone until the server says otherwise; hirdir's default too. */
export const DEFAULT_TIME_ZONE = 'America/New_York';

/** The zones in effect. Reading them in a template follows a change. */
export const zones = $state({
	/** The master zone, from `GET /api/time-zone`. */
	master: DEFAULT_TIME_ZONE,
	/** The zone the view picks, or null for the master zone. */
	view: null as string | null
});

/**
 * The zone times are shown in now.
 *
 * @returns The view's zone, else the master zone.
 */
export function shownZone(): string {
	return zones.view ?? zones.master;
}

/** The parts of a moment on a zone's wall clock. */
export interface WallClock {
	year: number;
	/** 1 to 12. */
	month: number;
	day: number;
	/** 0 to 23. */
	hour: number;
	minute: number;
	second: number;
	/** `Mon` to `Sun`. */
	weekday: string;
}

const formats = new Map<string, Intl.DateTimeFormat>();

function wallFormat(zone: string): Intl.DateTimeFormat {
	let format = formats.get(zone);
	if (!format) {
		format = new Intl.DateTimeFormat('en-US', {
			timeZone: zone,
			hourCycle: 'h23',
			year: 'numeric',
			month: 'numeric',
			day: 'numeric',
			hour: 'numeric',
			minute: 'numeric',
			second: 'numeric',
			weekday: 'short'
		});
		formats.set(zone, format);
	}
	return format;
}

/**
 * A time zone's standard name, so that two spellings of one zone compare equal.
 *
 * @param name - An IANA name in any case, or another name for the zone: for
 *   example `america/chicago` or `US/Central`.
 * @returns The name the browser gives the zone, such as `America/Chicago`;
 *   null if the browser does not know the zone.
 */
export function standardZone(name: string | null | undefined): string | null {
	if (!name) return null;
	try {
		return wallFormat(name).resolvedOptions().timeZone;
	} catch {
		return null;
	}
}

/** How the server and the sites write each zone, by its standard name. */
const spellings = new Map<string, string>();

/**
 * A zone as the server or a site writes it, kept to show.
 *
 * The browser may give a zone an older name: Chrome gives `Asia/Kolkata` as
 * `Asia/Calcutta`. So zones are compared by the name the browser gives, and
 * shown as they were written.
 *
 * @param name - A zone as written, such as `Asia/Kolkata`.
 * @returns Its standard name, or null if the browser does not know the zone.
 */
export function spelledZone(name: string | null | undefined): string | null {
	const zone = standardZone(name);
	if (zone && name && !spellings.has(zone)) spellings.set(zone, name);
	return zone;
}

/**
 * A zone's IANA name as the server or a site writes it.
 *
 * @param zone - A zone by its standard name.
 * @returns The name it was written with, else the standard name.
 */
export function zoneLabel(zone: string): string {
	return spellings.get(zone) ?? zone;
}

function moment(at: string | Date): Date {
	return typeof at === 'string' ? new Date(at) : at;
}

/**
 * A moment on a zone's wall clock.
 *
 * @param at - The moment: an ISO time or a Date.
 * @param zone - An IANA zone; the zone shown if left out.
 * @returns Its year, month, day, hour, minute, second, and weekday there.
 */
export function wallClock(at: string | Date, zone: string = shownZone()): WallClock {
	const parts: Record<string, string> = {};
	for (const p of wallFormat(zone).formatToParts(moment(at))) parts[p.type] = p.value;
	return {
		year: Number(parts['year']),
		month: Number(parts['month']),
		day: Number(parts['day']),
		hour: Number(parts['hour']),
		minute: Number(parts['minute']),
		second: Number(parts['second']),
		weekday: parts['weekday'] ?? ''
	};
}

const pad = (n: number) => String(n).padStart(2, '0');
/** A year as four digits, as a `datetime-local` input wants it: `0999`. */
const padYear = (n: number) => String(n).padStart(4, '0');

/**
 * A wall clock's parts as a time value, read as if in UTC. Unlike
 * `Date.UTC`, which reads years 0 to 99 as 1900 to 1999, any year is itself.
 */
function utc(
	year: number,
	month: number,
	day: number,
	hour: number,
	minute: number,
	second: number
): number {
	const at = new Date(0);
	at.setUTCFullYear(year, month - 1, day);
	at.setUTCHours(hour, minute, second, 0);
	return at.getTime();
}

/**
 * A moment as a short clock time, with the weekday if it is not today.
 *
 * @param at - The moment: an ISO time or a Date.
 * @param zone - An IANA zone; the zone shown if left out.
 * @param now - Today's moment, for the test of "today".
 * @returns For example `14:05`, or `Mon 23:40`.
 */
export function clock(
	at: string | Date,
	zone: string = shownZone(),
	now: Date = new Date()
): string {
	const wall = wallClock(at, zone);
	const time = `${pad(wall.hour)}:${pad(wall.minute)}`;
	const today = wallClock(now, zone);
	const same = wall.year === today.year && wall.month === today.month && wall.day === today.day;
	return same ? time : `${wall.weekday} ${time}`;
}

/**
 * A moment written out in full, with the zone's name.
 *
 * @param at - The moment: an ISO time or a Date.
 * @param zone - An IANA zone; the zone shown if left out.
 * @returns For example `2026-12-10 14:05 EST`.
 */
export function dateTime(at: string | Date, zone: string = shownZone()): string {
	const w = wallClock(at, zone);
	return `${padYear(w.year)}-${pad(w.month)}-${pad(w.day)} ${pad(w.hour)}:${pad(w.minute)} ${zoneName(at, zone)}`;
}

const names = new Map<string, Intl.DateTimeFormat>();

/**
 * A zone's short name at a moment, which changes with summer time.
 *
 * @param at - The moment: an ISO time or a Date; now if left out.
 * @param zone - An IANA zone; the zone shown if left out.
 * @returns For example `EST` or `CDT`; `GMT+1` where English has no name for
 *   it; the zone itself if the browser does not know it.
 */
export function zoneName(at: string | Date = new Date(), zone: string = shownZone()): string {
	let format = names.get(zone);
	if (!format) {
		try {
			format = new Intl.DateTimeFormat('en-US', { timeZone: zone, timeZoneName: 'short' });
		} catch {
			return zone;
		}
		names.set(zone, format);
	}
	return format.formatToParts(moment(at)).find((p) => p.type === 'timeZoneName')?.value ?? zone;
}

/**
 * A zone's short names over a stretch of time: one name, or the name at each
 * end when summer time starts or ends in between.
 *
 * @param since - The first moment.
 * @param until - The last moment.
 * @param zone - An IANA zone; the zone shown if left out.
 * @returns For example `EST`, or `EDT – EST`.
 */
export function zoneNames(
	since: string | Date,
	until: string | Date,
	zone: string = shownZone()
): string {
	const [first, last] = [zoneName(since, zone), zoneName(until, zone)];
	return first === last ? last : `${first} – ${last}`;
}

/**
 * A stretch of time as clock times with the zone's name, which each end
 * carries when summer time starts or ends in between.
 *
 * @param since - The first moment.
 * @param until - The last moment.
 * @param zone - An IANA zone; the zone shown if left out.
 * @param now - Today's moment, for the test of "today".
 * @returns For example `20:00 – 08:00 EST`, or `20:00 EDT – 08:00 EST`.
 */
export function clockSpan(
	since: string | Date,
	until: string | Date,
	zone: string = shownZone(),
	now: Date = new Date()
): string {
	const [first, last] = [zoneName(since, zone), zoneName(until, zone)];
	const start = clock(since, zone, now) + (first === last ? '' : ` ${first}`);
	return `${start} – ${clock(until, zone, now)} ${last}`;
}

/**
 * A moment as a `datetime-local` input holds it: the zone's wall clock, to the minute.
 *
 * @param at - The moment: an ISO time or a Date.
 * @param zone - An IANA zone; the zone shown if left out.
 * @returns For example `2026-10-27T14:05`.
 */
export function toInput(at: string | Date, zone: string = shownZone()): string {
	const w = wallClock(at, zone);
	return `${padYear(w.year)}-${pad(w.month)}-${pad(w.day)}T${pad(w.hour)}:${pad(w.minute)}`;
}

/** How far a zone's wall clock is ahead of UTC at a moment, in milliseconds. */
function offset(ms: number, zone: string): number {
	const w = wallClock(new Date(ms), zone);
	const wall = utc(w.year, w.month, w.day, w.hour, w.minute, w.second);
	return wall - Math.floor(ms / 1000) * 1000;
}

/**
 * The moment a `datetime-local` input's value stands for, read in a zone.
 *
 * A wall time the zone skips, when summer time starts, is read with the
 * offset in force before the change (02:30 is taken as 03:30); a wall time
 * it has twice, when summer time ends, is the first of the two.
 *
 * @param text - For example `2026-10-27T14:05`, as the input holds it.
 * @param zone - An IANA zone; the zone shown if left out.
 * @returns The moment as an ISO time in UTC, or null if the text is not a
 *   date and time, such as month 13, 30 February, or 24:00.
 */
export function fromInput(text: string, zone: string = shownZone()): string | null {
	const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(text);
	if (!m) return null;
	const [year, month, day, hour, minute, second] = m.slice(1).map((n) => Number(n ?? 0));
	const wall = utc(year!, month!, day!, hour!, minute!, second!);
	// A part out of range moves the others on (13 months is a year and one):
	// the text is a real date and time only if it comes back the same.
	if (new Date(wall).toISOString().slice(0, 19) !== (m[6] ? text : `${text}:00`)) return null;
	// Read with the offsets in force an hour either side, and keep each reading
	// whose wall clock is the one typed: two when the hour comes twice, none in
	// the hour skipped, which then takes the offset from before the change.
	const guess = wall - offset(wall, zone);
	const readings = [guess - 3_600_000, guess + 3_600_000].map((ms) => wall - offset(ms, zone));
	const right = readings.filter((t) => t + offset(t, zone) === wall).sort((a, b) => a - b);
	return new Date(right[0] ?? readings[0]!).toISOString();
}
