import json
import os


def additional_context(result):
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    return output["additionalContext"]


def pretend_notes_owned_by_another_user(monkeypatch, notes):
    # Changing the file's owner would require root.
    notes_inode = notes.stat().st_ino
    real_fstat = os.fstat

    def fstat_with_notes_owned_by_another_user(fd):
        status = real_fstat(fd)
        if status.st_ino != notes_inode:
            return status
        fields = list(status)
        fields[4] = os.getuid() + 1
        return os.stat_result(fields)

    monkeypatch.setattr(os, "fstat", fstat_with_notes_owned_by_another_user)
