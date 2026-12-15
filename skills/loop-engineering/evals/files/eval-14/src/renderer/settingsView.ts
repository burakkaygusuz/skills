import { defaultSettings } from "../shared/settings.ts";
import type { Settings } from "../shared/settings.ts";

export function renderSettings(settings: Settings = defaultSettings): string {
  return `theme=${settings.theme} fontSize=${settings.fontSize}`;
}
