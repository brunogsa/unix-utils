#!/usr/bin/env python3
import json
import sys


def main(args, request):
    return {}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1:], json.load(sys.stdin))))
