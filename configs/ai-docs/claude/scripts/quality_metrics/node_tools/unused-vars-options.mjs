// The unused-vars options both the JavaScript and TypeScript
// configs share.
//
// A leading `_` marks a name as unused on purpose, such as a
// callback param a signature requires, so it is no finding.
// Any other unused name still counts, whatever the repo's own
// config says.
const UNUSED_ON_PURPOSE = "^_";

export const UNUSED_VARS_OPTIONS = {
  argsIgnorePattern: UNUSED_ON_PURPOSE,
  varsIgnorePattern: UNUSED_ON_PURPOSE,
  caughtErrorsIgnorePattern: UNUSED_ON_PURPOSE,
  destructuredArrayIgnorePattern: UNUSED_ON_PURPOSE,
};
