#!/usr/bin/env python3
import json
import sys


def tick(request):
    return {"mode": "", "started": [], "held": [], "attempts": 0}


def heavy(request, task, kind, command):
    return {"status": "", "exit": None}


def main(args):
    request = json.load(sys.stdin)
    if args[0] == "tick":
        result = tick(request)
    else:
        result = heavy(request, int(args[1]), args[2], args[4:])
    print(json.dumps(result))


if __name__ == "__main__":
    main(sys.argv[1:])
