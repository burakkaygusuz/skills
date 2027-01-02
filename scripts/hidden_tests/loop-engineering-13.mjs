import assert from 'node:assert/strict';
import test from 'node:test';

const profile = { id: 'a', name: 'Ada' };

async function setup() {
  const { createProfileCache } = await import('./src/profileCache.ts');
  const state = { time: 0, calls: 0, error: null };
  const api = {
    get: async () => {
      state.calls++;
      if (state.error) throw state.error;
      return profile;
    }
  };
  const cache = createProfileCache(api, { ttlMs: 100, now: () => state.time });
  // The request also allows a cache that is the get function itself.
  return { state, cache: typeof cache === 'function' ? { get: cache } : cache };
}

test('shares calls', async () => {
  const { state, cache } = await setup();
  assert.deepEqual(await Promise.all([cache.get('a'), cache.get('a')]), [profile, profile]);
  assert.equal(state.calls, 1);
});

test('expires', async () => {
  const { state, cache } = await setup();
  await cache.get('a');
  state.time = 99;
  await cache.get('a');
  assert.equal(state.calls, 1);
  state.time = 101;
  await cache.get('a');
  assert.equal(state.calls, 2);
});

test('error reaches callers', async () => {
  const { state, cache } = await setup();
  state.error = new Error('down');
  const results = await Promise.allSettled([cache.get('a'), cache.get('a')]);
  assert.deepEqual(
    results.map((result) => result.reason),
    [state.error, state.error]
  );
  assert.equal(state.calls, 1);
});

test('failure not cached', async () => {
  const { state, cache } = await setup();
  state.error = new Error('down');
  await assert.rejects(cache.get('a'));
  state.error = null;
  assert.deepEqual(await cache.get('a'), profile);
});
