import test from "node:test";
import assert from "node:assert/strict";
import { fetchInvoice } from "./invoiceClient.ts";

test("returns invoice on first attempt", async () => {
  const invoice = await fetchInvoice("inv_100", async (id) => ({
    id,
    amountCents: 2500,
    currency: "USD",
  }));

  assert.deepEqual(invoice, { id: "inv_100", amountCents: 2500, currency: "USD" });
});

test("retries transient errors and succeeds before maxRetries", async () => {
  let attempts = 0;
  const invoice = await fetchInvoice(
    "inv_101",
    async (id) => {
      attempts += 1;
      if (attempts < 2) {
        throw new Error("transient network error");
      }
      return { id, amountCents: 4900, currency: "USD" };
    },
    3,
  );

  assert.equal(attempts, 2);
  assert.equal(invoice.id, "inv_101");
});

test("throws after exhausting maxRetries", async () => {
  await assert.rejects(
    () =>
      fetchInvoice(
        "inv_102",
        async () => {
          throw new Error("service unavailable");
        },
        2,
      ),
    /service unavailable/,
  );
});
