import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const dir = dirname(fileURLToPath(import.meta.url));

test("DOM contains the checkout submit button", () => {
  const html = readFileSync(join(dir, "../src/ui/checkoutButton.html"), "utf8");
  assert.match(html, /id="checkout-submit"/);
  assert.match(html, /Complete Purchase/);
});
