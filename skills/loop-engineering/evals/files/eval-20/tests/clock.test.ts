import test from 'node:test';
import assert from 'node:assert/strict';
import { formatClock } from '../src/format/clock.ts';

test('shows minutes and seconds', () => {
  assert.equal(formatClock(75), '1:15');
});

test('keeps long clips in minutes', () => {
  assert.equal(formatClock(3630), '60:30');
});
