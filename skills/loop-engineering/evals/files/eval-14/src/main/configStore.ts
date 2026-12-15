import { readFileSync } from "node:fs";
import type { Settings } from "../shared/settings.ts";

export function readConfig(path: string): Settings {
  return JSON.parse(readFileSync(path, "utf8"));
}
