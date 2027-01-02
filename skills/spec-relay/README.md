# Spec Relay

Use Spec Relay to build an app from a specification over several sessions. It turns the specification into a list of features, then builds and tests them one at a time, as a user would.

![The agent turns a specification into a feature list and saves a baseline. In each session, it checks the baseline, smoke-tests passing features, then picks, builds, tests, marks and records one feature at a time. Explicit requirement changes go through a separate check before saving a new baseline.](../../docs/images/spec-relay-workflow.png)

The image shows the earlier script names. They are now `check_feature_list.py` and `with_server.py`.

[Install the skill](../../README.md#install). It needs Python 3.9+ and a system with `sh`, such as macOS or Linux. Git and `lsof` are optional. Then ask, for example:

- "Set up the app described in SPEC.md so later sessions can build it feature by feature."
- "Keep building. Pick up from the last session."
- "Change feature 2 to print only the most frequent word."

## How it protects your requirements

The agent cannot quietly change what you approved. A script compares the feature list with the last approved version and accepts only changes to the `passes` flags. It saves that version in Git under `refs/spec-relay/`, without a commit. You can also ask for a private copy outside the project.

## Credits

This skill adapts Anthropic's work on [long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) and [Claude's intelligence](https://claude.com/resources/articles/harnessing-claudes-intelligence).
