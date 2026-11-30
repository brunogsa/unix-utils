"""Name a Codex apply_patch call without the vendor adapter.

A guard asks this when its own read of the call failed, to
decide whether to fail closed. It stays out of
hook_vendor_adapter so it still works when that adapter crashed.
"""


def is_codex_apply_patch(payload):
    return (
        isinstance(payload, dict)
        and "turn_id" in payload
        and payload.get("tool_name") == "apply_patch"
    )
