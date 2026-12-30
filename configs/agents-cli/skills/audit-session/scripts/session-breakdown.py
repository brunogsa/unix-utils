import json


def main():
    print(json.dumps({
        "wall_seconds": 0,
        "overlap_seconds": 0,
        "compactions": 0,
        "total_tokens": None,
        "capacity": None,
        "review_yield": None,
        "phase_seconds": {
            "setup": 0,
            "execution": 0,
            "verification": 0,
            "repair": 0,
            "review": 0,
            "waits": 0,
        },
        "Bottlenecks": [],
        "Unnecessary": [],
        "Duplicates": [],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
