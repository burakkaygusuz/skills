import test from 'node:test';
import assert from 'node:assert/strict';
import { bumpPatch } from './version.js';

test('bumpPatch increments patch version by 1', () => {
  assert.equal(bumpPatch('1.2.3'), '1.2.4');
  assert.equal(bumpPatch('0.0.0'), '0.0.1');
});
