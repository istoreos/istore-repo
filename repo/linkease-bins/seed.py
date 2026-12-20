#!/usr/bin/env python3
"""One-time staging of currently published packages for feed cutover testing."""

import argparse
import json
import shutil
from pathlib import Path

from publish import FEEDS, package_names, read_info, validate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy-bin", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    args = parser.parse_args()
    if args.staging.exists():
        raise SystemExit(f"staging already exists: {args.staging}")
    names = package_names(json.loads(Path(__file__).with_name("contract.json").read_text()))
    all_names = names["arch"] | names["noarch"]
    apk = args.sdk / "staging_dir/host/bin/apk"
    counts = {}
    seen = set()
    for kind, arch, _, route in FEEDS:
        source = args.legacy_bin / ("packages" if kind == "ipk" else "apks") / arch / ("nas_luci" if route == "noarch" else "nas")
        target = args.staging / kind / arch
        target.mkdir(parents=True)
        selected = set()
        for path in sorted(source.glob("*." + kind)):
            if kind == "ipk":
                guess = path.name.split("_", 1)[0]
            else:
                guess = max((name for name in all_names if path.name.startswith(name + "-")), key=len, default=None)
            if guess not in names[route]:
                continue
            info = read_info(path, kind, apk)
            if info["name"] not in names[route]:
                continue
            validate(path, kind, arch, route, names, apk)
            if info["name"] in selected:
                raise SystemExit(f"multiple published versions of {info['name']} in {source}")
            selected.add(info["name"])
            seen.add(info["name"])
            shutil.copy2(path, target / path.name)
        counts[f"{kind}/{arch}"] = len(selected)
    print(json.dumps({"staged": counts, "source_only": sorted(all_names - seen)}, indent=2))


if __name__ == "__main__":
    main()
