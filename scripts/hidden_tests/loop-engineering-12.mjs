import assert from "node:assert/strict";
import test from "node:test";

const transient = (message) => Object.assign(new Error(message), { transient: true });

// Each outcome is a status to return or an error to throw.
async function push(t, outcomes) {
  const { pushEvents } = await import("./src/sync.ts");
  const delays = [];
  t.mock.method(globalThis, "setTimeout", (done, ms) => {
    delays.push(ms);
    queueMicrotask(done);
  });
  let calls = 0;
  const post = async () => {
    const outcome = outcomes[calls++];
    if (outcome instanceof Error) throw outcome;
    return { status: outcome };
  };
  const result = await pushEvents({ post }, []).catch((error) => error);
  return { result, calls, delays };
}

test("retries transient", async (t) => {
  const { result, calls } = await push(t, [transient("busy"), 202]);
  assert.deepEqual({ result, calls }, { result: 202, calls: 2 });
});

test("calls and delays", async (t) => {
  const { calls, delays } = await push(t, ["1", "2", "3"].map(transient));
  assert.deepEqual({ calls, delays }, { calls: 3, delays: [200, 400] });
});

test("rejects with last error", async (t) => {
  const errors = ["1", "2", "3"].map(transient);
  const { result } = await push(t, errors);
  assert.equal(result, errors[2]);
});

test("fatal fails at once", async (t) => {
  const fatal = new Error("fatal");
  const { result, calls } = await push(t, [fatal, 202]);
  assert.equal(result, fatal);
  assert.equal(calls, 1);
});
