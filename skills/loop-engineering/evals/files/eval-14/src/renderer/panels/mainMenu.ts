import { renderStatus } from "../statusBar.ts";
import type { WindowState } from "../../shared/mainProcessTypes.ts";

export function renderMainMenu(state: WindowState): string {
  return `File Edit View | ${renderStatus(state)}`;
}
