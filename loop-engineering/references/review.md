# Review checklist

Review the changes in the diff.

Where they apply, check these areas:

- Requirements and edge cases
- Error handling
- Compatibility
- Architectural boundaries
- Complexity and maintainability
- Authentication and authorization
- Injection and secret exposure
- Privacy
- Resource use
- Concurrency and data integrity
- UX, accessibility, and load or error states
- Visual layout and rendered output for UI changes
- Documentation and usage updates

For UI changes, use a headless browser or browser tool to render the application if one is available. Before you report the check as `NOT RUN`, search for a browser tool. Capture screenshots or video. Inspect the layout, visibility, and interaction states. Do not rely on DOM unit tests alone. A DOM element can appear outside the visible area of the screen.

For each finding, include these details:

- Severity
- Scope tag (`in-scope` or `out-of-scope`)
- File and location (if they are available)
- Evidence
- Impact
- Targeted fix (and the resolution, if you applied a fix)

Example format:

- `[HIGH] [in-scope] src/reserve.ts:58 — The stock check lacks a lock | Orders oversell stock | Lock the stock update.`

Assign severity with these definitions:

- `CRITICAL`: Use this level for a severe security defect, data loss, or system failure.
- `HIGH`: Use this level for a major correctness, security, or reliability defect.
- `MEDIUM`: Use this level for a moderate weakness that does not block approval.
- `LOW`: Use this level for a minor improvement.

In-scope `CRITICAL` and `HIGH` findings block approval. Report out-of-scope findings under `Open risks`. Report them under `Blockers` only if they stop in-scope work or verification. Do not expand scope to fix out-of-scope findings. Severity depends on context. Explain any decision that blocks approval. Do not invent findings only to fill categories.

If the user gives approval and an independent reviewer is available, use the reviewer in a new session. Do not give the reviewer the author’s internal reasoning trace. Give the reviewer these items:

- Task description
- Acceptance criteria
- Repository engineering standards (such as `AGENTS.md` or style guides)
- Actual diff and access to surrounding files
- Validation evidence
- Rendered screenshots or video (for UI changes)

To avoid approval bias, do not tell the reviewer to approve the changes.

Label the review type accurately:

- Use `Independent review` when a separate reviewer inspects your edits. Also use `Independent review` when you review another author's code or PR in `REVIEW_ONLY`.
- Use `Self-review` when you review code that you authored in the same session without a separate reviewer.

After you correct the problems, run the Phase 2 checks again. Review all changes again. Tests that pass give only part of the evidence that the code is correct.
