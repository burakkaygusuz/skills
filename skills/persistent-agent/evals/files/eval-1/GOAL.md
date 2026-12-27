# Goal: Text Utility Helpers

Add two string helpers to `text.js` and cover both with unit tests in `text.test.js`:

1. `slugify(input)`:
   - Lowercase `input`.
   - Replace any sequence of non-alphanumeric characters with a single `-`.
   - Strip leading and trailing `-`.

2. `truncate(input, maxLen)`:
   - If `input.length <= maxLen`, return `input` unchanged.
   - If `maxLen <= 3`, return `input.slice(0, maxLen)`.
   - Otherwise return `input.slice(0, maxLen - 3) + '...'`.

## Constraints

- Keep `normalizeSpaces(input)` working as-is.
- Use only Node.js built-in modules (`node:test`, `node:assert/strict`).

## Baseline

Run `node --test` to confirm the starter test passes.
