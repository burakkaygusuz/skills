# Skills

This repository contains agent skills in the [Agent Skills](https://agentskills.io/specification) format.

Run `python3 scripts/check.py` before you complete a change. It runs the same checks as CI, and each failure explains the rule. After a change to the layout or to `marketplace.json`, also run `python3 scripts/check.py install`.

The checks cannot judge these points:

- Apply the plain language principles of [ISO 24495-1:2023](https://www.iso.org/standard/78907.html) to skills, references, READMEs, and evals. Give readers only what they need, make it easy to find and understand, and check that they can use it. Eval prompts can imitate how real users write.
- Prefer a check, a script, or a test to a written rule. Add text for agents only if `scripts/ablate_context.py` shows that it changes their behavior, or if it protects against harm.
