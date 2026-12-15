import type { WindowState } from "../shared/mainProcessTypes.ts";

export function defaultWindowState(): WindowState {
  return { width: 1280, height: 800, maximized: false };
}
