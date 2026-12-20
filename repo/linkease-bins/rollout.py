#!/usr/bin/env python3
"""Validate the selected app batches and current direct-feed snapshot."""

import argparse
import json
from pathlib import Path

from publish import FEEDS


def load_state(directory):
    contract = json.loads((directory / "contract.json").read_text())
    state = json.loads((directory / "migration.json").read_text())
    if state.get("schema_version") != 1:
        raise ValueError("unsupported migration state")
    batches = state["batches"]
    flattened = [app for batch in batches for app in batch]
    if not batches or any(not batch for batch in batches):
        raise ValueError("migration has an empty batch")
    if len(flattened) != len(set(flattened)) or set(flattened) != set(contract["apps"]):
        raise ValueError("migration batches must contain each selected app exactly once")
    active = state["active_batches"]
    if not isinstance(active, int) or isinstance(active, bool) or not 0 <= active <= len(batches):
        raise ValueError("invalid active batch count")
    if len(state["not_yet_published"]) != len(set(state["not_yet_published"])):
        raise ValueError("duplicate unpublished package")
    return contract, state, set(app for batch in batches[:active] for app in batch)


def validate_snapshot(contract, state, snapshot):
    manifest = json.loads((snapshot / "snapshot.json").read_text())["feeds"]
    unpublished = set(state["not_yet_published"])
    expected_keys = {f"{kind}/{arch}/{feed}" for kind, arch, feed, _ in FEEDS}
    if set(manifest) != expected_keys:
        raise ValueError("snapshot must contain exactly the six selected feeds")
    all_names = {name for routes in contract["apps"].values()
                 for name in routes["arch"] + routes["noarch"]}
    if not unpublished <= all_names:
        raise ValueError("unpublished list contains an unselected package")
    for kind, arch, feed, route in FEEDS:
        key = f"{kind}/{arch}/{feed}"
        actual = [record["name"] for record in manifest[key]]
        if len(actual) != len(set(actual)):
            raise ValueError(f"duplicate package name in {key}")
        expected = {name for routes in contract["apps"].values() for name in routes[route]} - unpublished
        if set(actual) != expected:
            raise ValueError(f"{key}: missing {sorted(expected - set(actual))}; extra {sorted(set(actual) - expected)}")
    return sum(map(len, manifest.values()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    contract, state, active = load_state(Path(__file__).resolve().parent)
    files = validate_snapshot(contract, state, args.snapshot)
    print(json.dumps({
        "active_batches": state["active_batches"],
        "migrated_apps": sorted(active),
        "remaining_apps": sorted(set(contract["apps"]) - active),
        "not_yet_published": state["not_yet_published"],
        "verified_package_files": files,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
