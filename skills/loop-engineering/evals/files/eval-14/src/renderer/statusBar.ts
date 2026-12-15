import type { WindowState } from "../shared/mainProcessTypes.ts";

export function renderStatus(state: WindowState): string {
  return state.maximized ? "maximized" : `${state.width}x${state.height}`;
}
