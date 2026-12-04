#!/usr/bin/env python3
import json
import sys


def main(args):
    print(json.dumps({"violations": [], "unfreeze_commits": []}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
