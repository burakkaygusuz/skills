import assert from "node:assert/strict";
import test from "node:test";

test("rounding fixed", async () => {
  const { applyDiscountCents } = await import("./src/pricing/discount.ts");
  assert.equal(applyDiscountCents(999, 15), 849);
  assert.equal(applyDiscountCents(1000, 10), 900);
});
