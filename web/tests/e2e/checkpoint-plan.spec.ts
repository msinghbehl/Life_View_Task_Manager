import { expect, test } from '@playwright/test';
import { buildPlan, monthEnds, splitTargets } from '../../src/lib/checkpointPlan';

// Ticket 147b D5: the plan Sheet proposes month-end weight targets by an even
// split, in scaled integers (POUNDS has one place: 215.0 lb is 2150). Pure
// functions, so no page is opened.

test.describe('splitTargets', () => {
  test('215.0 to 185.0 over five months is 6.0 lb a month', () => {
    expect(splitTargets(2150, 1850, 5)).toEqual([2090, 2030, 1970, 1910, 1850]);
  });

  test('a target above the start climbs the same way', () => {
    expect(splitTargets(1850, 2000, 5)).toEqual([1880, 1910, 1940, 1970, 2000]);
  });

  test('rounds each month to 0.1 lb and lands the last month exactly on the target', () => {
    expect(splitTargets(2150, 1849, 3)).toEqual([2050, 1949, 1849]);
    expect(splitTargets(2000, 1999, 3)).toEqual([2000, 1999, 1999]);
  });

  test('a half rounds away from the start in both directions', () => {
    expect(splitTargets(2150, 2145, 2)).toEqual([2147, 2145]);
    expect(splitTargets(2145, 2150, 2)).toEqual([2148, 2150]);
  });

  test('one month is the target alone, and no months is nothing', () => {
    expect(splitTargets(2150, 1850, 1)).toEqual([1850]);
    expect(splitTargets(2150, 1850, 0)).toEqual([]);
  });
});

test.describe('monthEnds mirrors core.goal_checkpoints.month_ends', () => {
  const cases: [string, string, string[]][] = [
    ['2026-12-01', '2027-04-30', ['2026-12-31', '2027-01-31', '2027-02-28', '2027-03-31', '2027-04-30']],
    ['2026-12-10', '2027-02-14', ['2026-12-31', '2027-01-31', '2027-02-14']],
    ['2026-12-10', '2026-12-20', ['2026-12-20']],
    ['2027-01-31', '2027-02-28', ['2027-01-31', '2027-02-28']],
    ['2028-01-15', '2028-03-01', ['2028-01-31', '2028-02-29', '2028-03-01']],
  ];
  for (const [today, target, ends] of cases) {
    test(`${today} to ${target}`, () => {
      expect(monthEnds(today, target)).toEqual(ends);
    });
  }

  test('a past or malformed date has no months', () => {
    expect(monthEnds('2026-12-01', '2026-11-30')).toEqual([]);
    expect(monthEnds('2026-12-01', '')).toEqual([]);
  });
});

test.describe('buildPlan gates Save the way the server would refuse', () => {
  const form = {
    today: '2026-12-01',
    targetDate: '2027-04-30',
    start: '215.0',
    end: '185.0',
    months: ['209.0', '203.0', '197.0', '191.0'],
    acknowledged: true,
  };

  test('a valid form is the payload the server takes, in scaled integers', () => {
    expect(buildPlan(form)).toEqual({
      ok: true,
      payload: {
        target_date: '2027-04-30',
        start_value: 2150,
        target_value: 1850,
        weight_targets: [2090, 2030, 1970, 1910, 1850],
      },
    });
  });

  const refused: [string, Partial<typeof form>, string][] = [
    ['no date', { targetDate: '' }, 'Pick a target date'],
    ['a past date', { targetDate: '2026-11-30' }, 'Pick a target date'],
    ['no start', { start: '' }, "today's weight"],
    ['no end', { end: 'abc' }, 'end weight'],
    ['start equals end', { end: '215.0' }, 'differ'],
    ['a blank month', { months: ['209.0', '', '197.0', '191.0'] }, 'Jan 31'],
    ['a month moving away', { months: ['209.0', '210.0', '197.0', '191.0'] }, 'Jan 31'],
    ['a month past the end', { months: ['209.0', '203.0', '197.0', '184.0'] }, 'Mar 31'],
    ['unacknowledged', { acknowledged: false }, 'permanent'],
  ];
  for (const [name, change, words] of refused) {
    test(`refuses ${name}`, () => {
      const result = buildPlan({ ...form, ...change });
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.problem).toContain(words);
    });
  }
});
