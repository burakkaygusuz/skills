import test from 'node:test';
import assert from 'node:assert/strict';
import { formatNote } from './notes.js';

test('formatNote trims title and body into markdown', () => {
  assert.equal(formatNote('  Meeting  ', '  Review roadmap  '), '# Meeting\n\nReview roadmap\n');
});
