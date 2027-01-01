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
    rules: {
      "array-callback-return": "error",
      "no-async-promise-executor": "error",
      "no-eval": "error",
      "no-implicit-coercion": "error",
      "no-return-assign": "error",
      "no-shadow": "error",
      "no-template-curly-in-string": "error",
      "no-unmodified-loop-condition": "error",
      "no-unused-expressions": "error",
      "no-use-before-define": ["error", { functions: false }],
      "require-atomic-updates": "error",
      eqeqeq: "error",
      "no-var": "error",
      "prefer-const": "error",
    },
  },
];
