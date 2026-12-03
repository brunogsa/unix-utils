'use strict';

// Requires-npm: typescript - native JavaScript and TS lexer

const { readFileSync } = require('node:fs');
const { createRequire } = require('node:module');
const { resolve } = require('node:path');

function loadScanner(load) {
  try {
    const candidate = load();
    if (typeof candidate?.createScanner === 'function' && candidate.ScriptTarget) {
      return candidate;
    }
  } catch {
    return null;
  }
  return null;
}

function scanComments(ts, text) {
  const scanner = ts.createScanner(ts.ScriptTarget.Latest, false, ts.LanguageVariant.Standard, text);
  const syntax = ts.SyntaxKind;
  const ranges = [];
  const templateBraces = [];

  // TypeScript needs an explicit rescan of a template's `}`
  // before its scanner can read the next interpolation.
  function trackToken(kind) {
    if (kind === syntax.SingleLineCommentTrivia || kind === syntax.MultiLineCommentTrivia) {
      ranges.push({ start: scanner.getTokenPos(), end: scanner.getTextPos() });
    } else if (kind === syntax.TemplateHead || kind === syntax.TemplateMiddle) {
      templateBraces.push(true);
    } else if (kind === syntax.OpenBraceToken) {
      templateBraces.push(false);
    } else if (kind === syntax.CloseBraceToken && templateBraces.pop()) {
      trackToken(scanner.reScanTemplateToken(false));
    }
  }

  for (let kind = scanner.scan(); kind !== syntax.EndOfFileToken; kind = scanner.scan()) {
    trackToken(kind);
  }
  return ranges;
}

function main() {
  const { file, text } = JSON.parse(readFileSync(0, 'utf8'));
  const ts = loadScanner(() => require('typescript'))
    || loadScanner(() => createRequire(resolve(file))('typescript'));
  if (!ts) {
    process.stderr.write(
      `no TypeScript with a JS scanner API found for ${file} - ` +
      "run install.sh, or 'npm install' in this script's own directory\n",
    );
    return 2;
  }
  process.stdout.write(JSON.stringify(scanComments(ts, text)));
  return 0;
}

if (process.argv[2] === '--help') {
  process.stdout.write(
    'Usage: node read-typescript-comments.js < request.json\n' +
    'Input: UTF-8 JSON object with file and text strings.\n' +
    'Output: JSON comment ranges measured in UTF-16 code units.\n' +
    'Exit: 0 on success or 2 if the TypeScript scanner is unavailable.\n',
  );
} else {
  process.exitCode = main();
}
