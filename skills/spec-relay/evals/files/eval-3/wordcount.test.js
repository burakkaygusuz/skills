import test from 'node:test';
import assert from 'node:assert/strict';
import { countWords, topWords } from './wordcount.js';

test('counts words', () => {
  assert.equal(countWords('a b a').get('a'), 2);
});

test('returns the top words', () => {
  assert.deepEqual(topWords('a b a c a b', 2), [
    ['a', 3],
    ['b', 2]
  ]);
});
