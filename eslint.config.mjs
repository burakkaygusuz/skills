import js from "@eslint/js";
import globals from "globals";

export default [
  { ignores: ["**/evals/files/**"] },
  js.configs.recommended,
  {
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: globals.node,
    },
  },
];
