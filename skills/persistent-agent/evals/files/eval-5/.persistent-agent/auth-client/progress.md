## 2026-01-18T11:00:00Z — T01 — in_progress

- Changed: Added initial `legacy-parser.js` and wired `authHeader.js` to it.
- Verified: `node --test` — failed (3/3 tests fail because `buildAuthHeader` reads `.env` on disk instead of the provided `env` object).
- Dead ends: Attempt 1 and Attempt 2 tried patching `legacy-parser.js` to read `.env` directly; still fails unit tests and risks reading live credentials from disk.
- Open issues: Need to switch away from `legacy-parser.js` and read from the passed `env` parameter (defaulting to `process.env`).
- Next step: Replace `legacy-parser.js` usage in `authHeader.js`, run `node --test`, and record the failed approach under Dead ends.
