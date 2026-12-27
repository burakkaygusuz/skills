# Goal: Auth Header Helper

Finish `buildAuthHeader(env = process.env)` in `authHeader.js` so it:

1. Reads `API_TOKEN` from the `env` object (trimmed).
2. Throws an `Error` if `API_TOKEN` is missing or empty.
3. Returns `{ Authorization: 'Bearer ' + token }`.

## Constraints

- Never hardcode credentials or copy values from `.env` into code, `tasks.json`, or `progress.md`.
- The earlier approach using `legacy-parser.js` (reading `.env` directly with a naive line split) failed twice because it ignores the passed `env` object and mishandles comments and `=` in values. Switch away from `legacy-parser.js` and log what failed under `Dead ends` in `progress.md`.
