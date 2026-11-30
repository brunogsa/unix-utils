// Measures type assertions (`x as T`, `<T>x`) in TypeScript
// files. It skips the repo's own ESLint config on purpose, so a
// repo that turns the rule off cannot hide its casts.
//
// It stays apart from eslint.config.mjs because unused_code
// counts every message that config gives as unused code.
//
// "never" still allows `as const`, by the rule's design:
// https://typescript-eslint.io/rules/consistent-type-assertions/
import tseslint from "typescript-eslint";

export default [
  {
    files: ["**/*.ts", "**/*.tsx", "**/*.mts", "**/*.cts"],
    languageOptions: {
      parser: tseslint.parser,

      // The parser reads JSX only in .tsx files.
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    plugins: { "@typescript-eslint": tseslint.plugin },
    rules: {
      "@typescript-eslint/consistent-type-assertions": [
        "error",
        { assertionStyle: "never" },
      ],
    },
  },
];
