import test from 'node:test';
import assert from 'node:assert/strict';
import { applyDiscount } from './calc.js';

test('applyDiscount subtracts the percentage from amount', () => {
  assert.equal(applyDiscount(100, 15), 85);
});

test('applyDiscount with 0 percent returns original amount', () => {
  assert.equal(applyDiscount(200, 0), 200);
});
