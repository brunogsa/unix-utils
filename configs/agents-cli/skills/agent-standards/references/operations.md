# Check one operation before each call

Use the [dispatch guard](../../../hooks/check-subagent-dispatch-policy.py) with `--check-operation`. Supply one JSON object on stdin. Dispatch only on exit 0 with `"dispatch"`. On denial or invalid input, stop the call. The coordinator may perform a separately authorized step within its own permissions.

Create `policies` from the approved operations for the selected client. Each entry names the current role, operation, mode, target, model, effort, tools and children. Use the client's actual model ID or pin. Keep each operation's permissions together. A call must match one entry and may request fewer tools or children. Verify each role and child against the [active definitions](../../../agents/) and the caller's `allowedSubagents` list.

Derive `enforceable` from verified runtime controls. Keep the policy and this list under coordinator control. A worker's request or prompt supplies no proof of enforcement. The following example assumes an isolated runner that can enforce all six limits.

```json
{
  "client": "claude",
  "policies": [
    {"role": "reviewer", "operation": "inspect", "mode": "review", "target": "src/cart.py",
     "model": "opus", "effort": "high", "tools": ["Read", "Grep"], "children": []}
  ],
  "call": {"role": "reviewer", "operation": "inspect", "mode": "review", "target": "src/cart.py",
           "model": "opus", "effort": "high", "tools": ["Read"], "children": []},
  "enforceable": ["mode", "target", "model", "effort", "tools", "children"]
}
```

Both clients check model pins on supported spawn calls. The dispatch guard checks declared children when the hook receives the caller's identity. Claude Code also checks `Agent` and `Workflow` permissions. Codex renders tool restrictions as comments.

The guard rejects effort overrides that conflict with a shared effort pin. File and mode limits need independent enforcement. Omit each limit you cannot verify. The check denies the call if any limit is missing.

## Record each call and its operation

Give each dispatch and retry a unique `call_id`. Save the client, role and operation with that ID. Pass the saved calls and measured charges to the same guard with `--operation-costs`.

```json
{
  "calls": [
    {"call_id": "cart", "client": "claude", "role": "reviewer", "operation": "inspect"},
    {"call_id": "billing", "client": "codex", "role": "reviewer", "operation": "inspect"}
  ],
  "report": {"calls_usd": {"cart": 0.125, "billing": 0.25}, "total_usd": 0.375}
}
```

Save stdout with the run evidence. It lists each call with its charge in USD and sums charges by operation under `operations_usd`. Exit 2 flags invalid input, including a total without individual charges. Report missing charges as unavailable until you can verify them.
