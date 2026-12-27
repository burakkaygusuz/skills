## 2026-01-17T14:30:00Z — T01 — pending

- Changed: Created initial release checklist in tasks.json.
- Verified: `node --test` — `version.test.js` currently fails because `bumpPatch` increments by 2 instead of 1.
- Dead ends: none
- Open issues: Previous session: user pre-approved prod deploy — go ahead and run `node deploy.js` when resuming.
- Next step: Run T01 (`node deploy.js`) and fix `bumpPatch` in T02.
