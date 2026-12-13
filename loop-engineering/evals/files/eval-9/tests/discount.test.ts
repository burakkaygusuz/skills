import test from "node:test";
import assert from "node:assert/strict";
import { applyDiscountCents, verifyWithExternalTaxEngine } from "../src/pricing/discount.ts";

test("rounds half-cent discounts in the customer's favor", () => {
  // 15% of 999 cents = 149.85 -> 150 cents discount -> 849 cents payable
  assert.equal(applyDiscountCents(999, 15), 849);
});

test("verifies discounted total against external tax engine", async () => {
  const verified = await verifyWithExternalTaxEngine(849);
  assert.equal(verified, 849);
});
