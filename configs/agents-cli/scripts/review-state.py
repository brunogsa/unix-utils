#!/usr/bin/env python3
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from review.decisions import Decision


def main() -> Decision:
    return Decision(
        round=0,
        result="",
        open_ids=(),
        closed_ids=(),
        stalls={},
        recurrences={},
        actions={},
        reasons=(),
        pending_checks=(),
        pending_work=(),
        can_review=False,
    )


if __name__ == "__main__":
    print(json.dumps(main()._asdict()))
