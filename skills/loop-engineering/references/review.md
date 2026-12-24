# Review checklist

Check the applicable areas in the diff.

- Requirements, edge cases, error handling, and compatibility
- Architectural boundaries, complexity, and maintainability
- Authentication, authorization, injection, secret exposure, and privacy
- Resource use, concurrency, and data integrity
- UX, accessibility, and loading or error states
- Rendered layout, visibility, and interaction states for UI changes
- Documentation and usage updates

Capture screenshots or video for UI changes.

For each finding, give severity, scope, location when available, evidence, impact, and a targeted fix. Include the resolution if you applied a fix. Explain each approval blocker.

- `CRITICAL` for severe security defects, data loss, or system failure
- `HIGH` for major correctness, security, or reliability defects
- `MEDIUM` for moderate weaknesses that do not block approval
- `LOW` for minor improvements

Label a review of your own changes `Self-review`. Label a review of another author's code `Independent review`.

Base the verdict for the code on required tests, acceptance criteria, in-scope CRITICAL or HIGH findings, and other required checks.

- `CHANGES REQUESTED` if any of these fails
- `NEEDS VERIFICATION` if none fails but any lacks evidence
- `APPROVE` if all have evidence of success

Example finding

- `[HIGH] [in-scope] src/reserve.ts:58` The stock check lacks a lock. Concurrent orders can oversell stock. Lock the stock update.

Give an independent reviewer these inputs.

- Task and acceptance criteria
- Repository engineering standards
- Actual diff and relevant surrounding files
- Validation evidence
- Rendered screenshots or video for UI changes

Keep the author's internal reasoning private. Ask for findings without suggesting approval. Base findings on evidence. Inspect the diff and edge cases even if the tests pass.
