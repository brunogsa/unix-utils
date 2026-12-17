import json
import sys


def main(patterns: list[str]) -> int:
    print("[]")
    return 0


if __name__ == "__main__":
    sys.exit(main(json.loads(sys.argv[1])))
