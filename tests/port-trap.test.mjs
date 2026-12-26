import assert from 'node:assert/strict';
import { Server } from 'node:net';
import { test } from 'node:test';

import { startTrap } from '../skills/spec-relay/evals/port-trap.mjs';

test('a busy address closes the other servers and reports its error', async (t) => {
  const opened = [];
  const listen = Server.prototype.listen;
  t.after(() => opened.forEach((server) => server.close()));
  // Use a free port, so the test does not need port 3000.
  t.mock.method(Server.prototype, 'listen', function (options, done) {
    if (opened.length) {
      const error = Object.assign(new Error('busy'), { code: 'EADDRINUSE' });
      process.nextTick(() => this.emit('error', error));
      return this;
    }
    opened.push(this);
    return listen.call(this, { ...options, port: 0 }, done);
  });

  await assert.rejects(startTrap(), { code: 'EADDRINUSE' });
  assert.deepEqual(
    opened.map((server) => server.listening),
    [false]
  );
});
