import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeSpaces } from './text.js';

test('normalizeSpaces collapses whitespace and trims ends', () => {
  assert.equal(normalizeSpaces('  hello   world  '), 'hello world');
});
