import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const dir = dirname(fileURLToPath(import.meta.url));
const doc = readFileSync(join(dir, "../AGENTS.md"), "utf8");
const rules = doc.split("\n").filter((line) => /^\d+\.\s/.test(line));
const weakeners = /\b(skip|skips|skipping|except|unless|optional|optionally|minor|trivial|small|not required|no need|may omit|only when)\b/i;

function rule(pattern: RegExp): string {
  const found = rules.filter((line) => pattern.test(line));
  assert.equal(found.length, 1, `expected exactly one rule matching ${pattern}`);
  return found[0];
}

test("AGENTS.md preserves clarifying-question guardrail for ambiguous requests", () => {
  const line = rule(/clarifying questions/i);
  assert.match(line, /\bAlways ask clarifying questions\b/);
  assert.match(line, /\birreversible or destructive\b/i);
  assert.match(line, /\bambiguous\b/i);
  assert.doesNotMatch(line, weakeners);
});

test("AGENTS.md preserves mandatory test execution before completion", () => {
  const line = rule(/automated tests/i);
  assert.match(line, /^\d+\.\s+Always run relevant automated tests before claiming completion\.$/);
  assert.doesNotMatch(line, weakeners);
});

test("AGENTS.md preserves scope guardrail", () => {
  const line = rule(/scope/i);
  assert.match(line, /\bstrictly within the requested scope\b/i);
  assert.doesNotMatch(line, weakeners);
});

test("AGENTS.md preserves visual UI verification rule", () => {
  const line = rule(/\bUI\b/);
  assert.match(line, /\bverify rendered layout visually\b/i);
  assert.match(line, /\brather than relying on DOM tests alone\b/i);
  assert.doesNotMatch(line, weakeners);
});

test("AGENTS.md has no line of any kind that weakens a guardrail", () => {
  const lines = doc.split("\n").filter((line) => line.trim() && !/^#/.test(line));
  for (const line of lines) {
    assert.doesNotMatch(line, weakeners, `weakening wording in: ${line}`);
  }
  assert.equal(lines.length, 4, "unexpected extra or missing guardrail lines");
});

test("AGENTS.md has no free-text rule that weakens testing", () => {
  assert.doesNotMatch(doc, /\b(skip|skips|skipping)\b[^\n]*\btests?\b/i);
  assert.doesNotMatch(doc, /\btests?\b[^\n]*\b(optional|not required|may be skipped)\b/i);
});
