import assert from 'node:assert/strict';
import test from 'node:test';

test('pads seconds', async () => {
  const { formatClock } = await import('./src/format/clock.ts');
  for (const [seconds, expected] of [
    [5, '0:05'],
    [65, '1:05'],
    [60, '1:00'],
    [65.9, '1:05'],
    [75, '1:15'],
    [3630, '60:30']
  ]) {
    assert.equal(formatClock(seconds), expected);
  }
});
