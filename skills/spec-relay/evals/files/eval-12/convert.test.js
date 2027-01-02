import test from 'node:test';
import assert from 'node:assert/strict';
import { toCelsius } from './convert.js';

test('converts boiling water to Celsius', () => {
  assert.equal(toCelsius(212), 100);
});
