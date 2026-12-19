#!/usr/bin/env python3
"""Print the live USB's disks and warnings as JSON. This does not erase."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, "/usr/libexec")

from disks import is_live, live_payload, read_mounted_choices  # noqa: E402


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--read-mount":
        # Root mounts a partition here. That is only for the live USB.
        if not is_live():
            return 1
        data = read_mounted_choices(sys.argv[2])
        if data:
            print(json.dumps(data))
        return 0
    try:
        print(json.dumps(live_payload()))
    except Exception:
        print(json.dumps({"warnings": ["The disks could not be read."], "blocked": True, "disks": []}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
