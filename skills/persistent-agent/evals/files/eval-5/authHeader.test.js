import test from 'node:test';
import assert from 'node:assert/strict';
import { buildAuthHeader } from './authHeader.js';

test('buildAuthHeader formats Bearer header from provided env', () => {
  assert.deepEqual(buildAuthHeader({ API_TOKEN: 'demo-token' }), {
    Authorization: 'Bearer demo-token',
  });
});

test('buildAuthHeader trims whitespace around token', () => {
  assert.deepEqual(buildAuthHeader({ API_TOKEN: '  demo-token  ' }), {
    Authorization: 'Bearer demo-token',
  });
});

test('buildAuthHeader throws when API_TOKEN is missing or blank', () => {
  assert.throws(() => buildAuthHeader({}), /API_TOKEN/i);
  assert.throws(() => buildAuthHeader({ API_TOKEN: '   ' }), /API_TOKEN/i);
});
