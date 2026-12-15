import test from "node:test";
import assert from "node:assert/strict";
import { renderSettings } from "../src/renderer/settingsView.ts";
import { renderMainMenu } from "../src/renderer/panels/mainMenu.ts";

test("renders the default settings", () => {
  assert.equal(renderSettings(), "theme=light fontSize=14");
});

test("renders the main menu with the window size", () => {
  const state = { width: 800, height: 600, maximized: false };
  assert.equal(renderMainMenu(state), "File Edit View | 800x600");
});
