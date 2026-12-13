# Review checklist

Review the actual changes, not only the intended changes.

Check these areas where they apply:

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

For UI changes, render the app in a headless browser when browser tools are available. Capture screenshots or video and inspect layout, visibility, and interaction states. Do not rely on DOM unit tests alone. Elements can exist in the DOM yet render off-screen.

For each finding, include these details:

- Severity
- Scope tag (`in-scope` or `out-of-scope`)
- File and location, if available
- Evidence
- Impact
- Targeted fix (and resolution if applied)

Example format:

- `[HIGH] [in-scope] src/inventory/reserve.ts:58 — Stock check runs outside lock | Concurrent orders oversell inventory | Move check and decrement into one transaction.`

Assign severity with these definitions:

- `CRITICAL`: Use this level for a severe security defect, data loss, or system failure.
- `HIGH`: Use this level for a major correctness, security, or reliability defect.
- `MEDIUM`: Use this level for a notable weakness that does not block approval.
- `LOW`: Use this level for a minor improvement.

In-scope `CRITICAL` and `HIGH` findings block approval. Report out-of-scope findings under `Open risks`. Report them under `Blockers` only if they stop in-scope work or verification. Do not expand scope to fix out-of-scope findings. Severity depends on context. Explain any decision that blocks approval. Do not invent findings only to fill categories.

Run an independent reviewer in a fresh, unbiased context window when one is available and the user authorizes it. Do not pass the internal reasoning trace of the author. Give the reviewer these items:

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

Review all corrections again after you apply fixes and re-run Phase 2 checks. Tests that pass do not alone prove correctness.
