# Diagnose a failed coverage build

A red coverage build reports failed tests or unloaded suites with an `error` line. Check the workspace's `package.json` for a `pre<script>` lifecycle hook on the test script.
The measurement script calls the test runner directly, skipping that hook and any service it starts.
- If the hook exists, record a `setup ask` during preparation. Include the workspace, hook name, full command chain and the source's `error` line.
  - Main runs the safe setup steps before refreshing measurements ([setup instructions](metrics-leg.md#2a-skipped-test-setup)).

- While that ask is open, never accept the 0% as the code's score, and never start a service or fix anything yourself.
  - [Why] The hook may hold destructive steps, and only main can screen them and start services.
