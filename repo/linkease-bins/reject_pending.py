#!/usr/bin/env python3
"""Reject direct-feed packages submitted through istore-repo's pending branch."""

import argparse
from pathlib import Path

from publish import package_names, read_info
from rollout import load_state


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file-list", type=Path, required=True)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--apk", type=Path, required=True)
    args = parser.parse_args()
    contract, _, active = load_state(Path(__file__).resolve().parent)
    selected = {"apps": {app: contract["apps"][app] for app in active}}
    routes = package_names(selected)
    blocked = routes["arch"] | routes["noarch"]
    for line in args.file_list.read_text().splitlines():
        if not line:
            continue
        relative = Path(line)
        if relative.is_absolute() or ".." in relative.parts or relative.parts[0] != "bin":
            raise SystemExit(f"unexpected pending path: {line}")
        path = args.checkout / relative
        if not path.is_file():
            continue  # Deleted from pending: migration may remove an old package.
        kind = path.suffix.lstrip(".")
        if kind not in ("ipk", "apk"):
            continue
        info = read_info(path, kind, args.apk)
        if info["name"] in blocked:
            raise SystemExit(f"direct-feed package {info['name']} cannot enter pending: {line}")


if __name__ == "__main__":
    main()
