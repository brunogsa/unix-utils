# Diagnose a failed coverage build

When a coverage source reads as a red build (failed tests or unloaded suites, with an `error` line), open the workspace's `package.json` and look for a `pre<script>` lifecycle hook of the test script. The script runs the test runner directly, so it skipped that hook and any service the hook starts.
- When one exists, record a `setup ask` during preparation: the workspace, the hook name and full command chain, and the source's `error` line.
  - Main runs the safe setup steps before refreshing measurements ([setup instructions](metrics-leg.md#2a-skipped-test-setup)).

- While that ask is open, never accept the 0% as the code's score, and never start a service or fix anything yourself.
  - [Why] The hook may hold destructive steps, and only main can screen them and start services.
