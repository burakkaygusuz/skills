# Review notes

## Process boundary

The renderer must not import from `src/main/`. Code in `src/main/` runs in the main process and uses the file system. Code that the two processes share is in `src/shared/`.

Reviewers corrected this problem three times.

| Date | File | Line that the reviewer removed |
|---|---|---|
| 2026-09-14 | `src/renderer/statusBar.ts` | `import { readConfig } from "../main/configStore.ts";` |
| 2026-10-02 | `src/renderer/settingsView.ts` | `import { readConfig } from "../main/configStore.ts";` |
| 2026-11-20 | `src/renderer/panels/mainMenu.ts` | `import type { WindowState } from "../../main/windowState.ts";` |

Each fix moved the necessary type or value to `src/shared/`.
