# Diagnose a failed coverage build

A failed coverage build reports failed tests or suites that could not load on an `error` line. Check the workspace's `package.json` for a `pre<script>` lifecycle hook on the test script.

The measurement script calls the test runner directly, skipping that hook and any service it starts.

- If the hook exists, record a `setup ask` during preparation. Include the workspace, hook name, full command chain and the source's `error` line.
  - The main session runs the safe setup steps before repeating measurements ([setup instructions](metrics-leg.md#2a-skipped-test-setup)).

- While that request is open, never accept 0% as the code’s score. Never start a service or try to fix anything yourself during that time.
  - [Why] A hook can contain destructive commands. Only the main session can screen them and start services.
