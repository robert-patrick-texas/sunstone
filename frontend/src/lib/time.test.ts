import { afterEach, describe, expect, it } from 'vitest';
import {
	DEFAULT_TIME_ZONE,
	clock,
	clockSpan,
	dateTime,
	fromInput,
	shownZone,
	spelledZone,
	standardZone,
	toInput,
	wallClock,
	zoneLabel,
	zoneName,
	zoneNames,
	zones
} from './time.svelte.ts';

afterEach(() => {
	zones.master = DEFAULT_TIME_ZONE;
	zones.view = null;
});

describe('the zone shown', () => {
	it('is the master zone unless the view picks one', () => {
		expect(shownZone()).toBe('America/New_York');
		zones.master = 'Europe/London';
		expect(shownZone()).toBe('Europe/London');
		zones.view = 'America/Chicago';
		expect(shownZone()).toBe('America/Chicago');
	});

	it('knows a zone by its standard name, however it is written', () => {
		expect(standardZone('America/Chicago')).toBe('America/Chicago');
		expect(standardZone('america/chicago')).toBe('America/Chicago');
		// Another name for the same zone, as the browser resolves it.
		expect(standardZone('US/Central')).toBe('America/Chicago');
		expect(standardZone('UTC')).toBe('UTC');
		expect(standardZone('Mars/Base')).toBeNull();
		expect(standardZone('')).toBeNull();
		expect(standardZone(null)).toBeNull();
	});

	it('is shown as the server or a site writes it, whatever the browser calls it', () => {
		// The browser may know a zone by an older name (Chrome and Node give
		// Asia/Kolkata as Asia/Calcutta); it is compared by that name.
		const zone = spelledZone('Asia/Kolkata');
		expect(zone).toBe(standardZone('Asia/Kolkata'));
		expect(zoneLabel(zone!)).toBe('Asia/Kolkata');
		// Another spelling of a zone already written keeps the first.
		expect(spelledZone('asia/kolkata')).toBe(zone);
		expect(zoneLabel(zone!)).toBe('Asia/Kolkata');
		// A zone no one wrote shows by its standard name.
		expect(zoneLabel('Europe/Oslo')).toBe('Europe/Oslo');
		expect(spelledZone('Mars/Base')).toBeNull();
	});

	it('is never the zone the tests run in', () => {
		// vite.config.ts runs the tests in Chatham, far from UTC and from the
		// master zone, so a time read in the browser's zone fails a test.
		expect(Intl.DateTimeFormat().resolvedOptions().timeZone).toBe('Pacific/Chatham');
	});
});

describe('times shown', () => {
	const at = '2026-12-10T19:05:00Z';

	it('are on the zone shown, not the browser', () => {
		const now = new Date('2026-12-10T20:00:00Z');
		expect(clock(at, undefined, now)).toBe('14:05');
		zones.view = 'America/Chicago';
		expect(clock(at, undefined, now)).toBe('13:05');
		expect(clock(at, 'Asia/Tokyo', new Date('2026-12-11T01:00:00Z'))).toBe('04:05');
	});

	it('carry the weekday when not today in that zone', () => {
		// 04:30 UTC on Friday is 23:30 on Thursday in New York.
		const late = '2026-12-11T04:30:00Z';
		expect(clock(late, undefined, new Date('2026-12-11T12:00:00Z'))).toBe('Thu 23:30');
		expect(clock(late, 'UTC', new Date('2026-12-11T12:00:00Z'))).toBe('04:30');
	});

	it('are written out in full with the zone name, which follows summer time', () => {
		expect(dateTime(at)).toBe('2026-12-10 14:05 EST');
		expect(dateTime('2026-07-01T12:00:00Z')).toBe('2026-07-01 08:00 EDT');
		expect(dateTime(at, 'America/Chicago')).toBe('2026-12-10 13:05 CST');
		expect(zoneName(at, 'UTC')).toBe('UTC');
	});

	it('name a zone the browser does not know by its own name', () => {
		expect(zoneName(at, 'Mars/Base')).toBe('Mars/Base');
		zones.view = 'Mars/Base';
		expect(zoneName()).toBe('Mars/Base');
	});

	it('name each end of a span when summer time ends in between', () => {
		// New York's clocks go back at 02:00 EDT on 1 November 2026.
		const since = '2026-11-01T00:00:00Z';
		const until = '2026-11-01T13:00:00Z';
		const now = new Date(until);
		expect(zoneNames(since, until)).toBe('EDT – EST');
		expect(clockSpan(since, until, undefined, now)).toBe('Sat 20:00 EDT – 08:00 EST');
		const winter = ['2026-12-10T01:00:00Z', '2026-12-10T13:00:00Z'] as const;
		expect(zoneNames(...winter)).toBe('EST');
		expect(clockSpan(...winter, undefined, new Date(winter[1]))).toBe('Wed 20:00 – 08:00 EST');
	});

	it('write a year before 1000 with four digits', () => {
		expect(dateTime('0999-06-01T12:00:00Z', 'UTC')).toBe('0999-06-01 12:00 UTC');
		expect(toInput('0002-06-01T12:00:00Z', 'UTC')).toBe('0002-06-01T12:00');
	});

	it('read the wall clock of a zone', () => {
		expect(wallClock('2026-12-10T05:00:00Z', 'America/New_York')).toEqual({
			year: 2026,
			month: 12,
			day: 10,
			hour: 0,
			minute: 0,
			second: 0,
			weekday: 'Thu'
		});
	});
});

describe('typed times', () => {
	it('are read and written in the zone shown', () => {
		expect(toInput('2026-12-10T19:05:00Z')).toBe('2026-12-10T14:05');
		expect(fromInput('2026-12-10T14:05')).toBe('2026-12-10T19:05:00.000Z');
		zones.view = 'Asia/Kolkata';
		expect(toInput('2026-12-10T19:05:00Z')).toBe('2026-12-11T00:35');
		expect(fromInput('2026-12-11T00:35')).toBe('2026-12-10T19:05:00.000Z');
	});

	it('take the first of an hour that comes twice', () => {
		// New York's clocks go back at 02:00 EDT on 1 November 2026.
		expect(fromInput('2026-11-01T01:30')).toBe('2026-11-01T05:30:00.000Z');
		expect(fromInput('2026-11-01T02:30')).toBe('2026-11-01T07:30:00.000Z');
		expect(fromInput('2026-11-01T00:30')).toBe('2026-11-01T04:30:00.000Z');
	});

	it('move an hour skipped forward', () => {
		// New York's clocks go forward at 02:00 EST on 8 March 2026.
		expect(fromInput('2026-03-08T02:30')).toBe('2026-03-08T07:30:00.000Z');
		expect(fromInput('2026-03-08T03:30')).toBe('2026-03-08T07:30:00.000Z');
		expect(fromInput('2026-03-08T01:30')).toBe('2026-03-08T06:30:00.000Z');
	});

	it('come back as typed', () => {
		for (const text of ['2026-01-31T23:59', '2026-06-15T00:00', '2026-11-01T03:00']) {
			const at = fromInput(text);
			expect(at && toInput(at)).toBe(text);
		}
	});

	it('refuse what is not a date and time', () => {
		expect(fromInput('')).toBeNull();
		expect(fromInput('tomorrow')).toBeNull();
		expect(fromInput('2026-12-10')).toBeNull();
	});

	it('refuse parts out of range, not roll them over', () => {
		for (const text of [
			'2026-13-01T00:00',
			'2026-00-10T00:00',
			'2026-12-00T00:00',
			'2026-02-30T00:00',
			'2026-02-29T00:00',
			'2026-04-31T00:00',
			'2026-12-10T24:00',
			'2026-12-10T12:60',
			'2026-12-10T12:00:60'
		]) {
			expect(fromInput(text), text).toBeNull();
		}
		expect(fromInput('2028-02-29T00:00', 'UTC')).toBe('2028-02-29T00:00:00.000Z');
		expect(fromInput('2026-12-10T12:00:30', 'UTC')).toBe('2026-12-10T12:00:30.000Z');
	});

	it('keep a year below 1000 as typed, in any zone', () => {
		for (const zone of ['America/New_York', 'UTC', 'Pacific/Chatham', 'Australia/Lord_Howe']) {
			for (const year of ['0001', '0002', '0020', '0202', '0999', '2026']) {
				const text = `${year}-03-15T12:30`;
				const at = fromInput(text, zone);
				expect(at && toInput(at, zone), `${text} ${zone}`).toBe(text);
			}
		}
		expect(fromInput('0002-03-15T12:30', 'UTC')).toBe('0002-03-15T12:30:00.000Z');
	});

	it('keep a year typed digit by digit over a filled field', () => {
		// The pair the forms bind a datetime-local field with (MaintenanceForm,
		// OnCallPanel, OverrideForm, RuleForm). The browser sends the text after
		// each digit; Svelte writes get() back to the field when it differs.
		let at = fromInput('2026-12-10T14:05') ?? '';
		const get = () => at && toInput(at);
		const set = (text: string) => (at = fromInput(text) ?? '');
		for (const text of [
			'0002-12-10T14:05',
			'0020-12-10T14:05',
			'0202-12-10T14:05',
			'2026-12-10T14:05'
		]) {
			set(text);
			expect(get()).toBe(text);
		}
		expect(at).toBe('2026-12-10T19:05:00.000Z');
	});
});

describe('zones far from the master zone', () => {
	it('Lord Howe Island moves its clocks by half an hour', () => {
		const zone = 'Australia/Lord_Howe';
		expect(fromInput('2026-07-01T12:00', zone)).toBe('2026-07-01T01:30:00.000Z');
		expect(fromInput('2026-12-10T12:00', zone)).toBe('2026-12-10T01:00:00.000Z');
		expect(zoneName('2026-07-01T00:00:00Z', zone)).toBe('GMT+10:30');
		expect(zoneName('2026-12-01T00:00:00Z', zone)).toBe('GMT+11');
		// Summer time starts at 02:00 on 4 October 2026: 02:15 is skipped.
		expect(fromInput('2026-10-04T01:59', zone)).toBe('2026-10-03T15:29:00.000Z');
		expect(fromInput('2026-10-04T02:15', zone)).toBe('2026-10-03T15:45:00.000Z');
		expect(fromInput('2026-10-04T02:30', zone)).toBe('2026-10-03T15:30:00.000Z');
		// It ends at 02:00 on 5 April 2026: 01:45 comes twice, the first is taken.
		expect(fromInput('2026-04-05T01:45', zone)).toBe('2026-04-04T14:45:00.000Z');
		expect(toInput('2026-04-04T15:15:00Z', zone)).toBe('2026-04-05T01:45');
	});

	it('Sydney has its summer time in December', () => {
		const zone = 'Australia/Sydney';
		expect(fromInput('2026-12-10T12:00', zone)).toBe('2026-12-10T01:00:00.000Z');
		expect(fromInput('2026-07-01T12:00', zone)).toBe('2026-07-01T02:00:00.000Z');
		expect(zoneNames('2026-03-31T00:00:00Z', '2026-04-30T00:00:00Z', zone)).toBe('GMT+11 – GMT+10');
		// Summer time starts on 4 October 2026 and ends on 5 April 2026.
		expect(fromInput('2026-10-04T02:30', zone)).toBe('2026-10-03T16:30:00.000Z');
		expect(fromInput('2026-04-05T02:30', zone)).toBe('2026-04-04T15:30:00.000Z');
	});

	it('Chatham is 12:45 ahead of UTC, 13:45 in summer, and a day ahead', () => {
		const zone = 'Pacific/Chatham';
		expect(fromInput('2026-12-10T12:00', zone)).toBe('2026-12-09T22:15:00.000Z');
		expect(fromInput('2026-07-01T12:00', zone)).toBe('2026-06-30T23:15:00.000Z');
		expect(toInput('2026-12-09T22:15:00Z', zone)).toBe('2026-12-10T12:00');
		expect(dateTime('2026-06-30T23:15:00Z', zone)).toBe('2026-07-01 12:00 GMT+12:45');
		expect(clock('2026-12-10T10:59:00Z', zone, new Date('2026-12-10T10:59:00Z'))).toBe('00:44');
		// Summer time starts at 02:45 on 27 September 2026: 03:00 is skipped.
		expect(fromInput('2026-09-27T03:00', zone)).toBe('2026-09-26T14:15:00.000Z');
		expect(fromInput('2026-09-27T03:45', zone)).toBe('2026-09-26T14:00:00.000Z');
		expect(fromInput('2026-04-05T03:00', zone)).toBe('2026-04-04T13:15:00.000Z');
	});
});
