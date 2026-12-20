#!/usr/bin/env python3
"""Compare selected package versions and exact files in old and new feeds."""

import argparse
import json
import shlex
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from publish import FEEDS

BASE = "https://istore.linkease.com"


def fetch(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as response:
        return response.read()


def ipk_index(data):
    result = {}
    for block in data.decode().strip().split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if ": " in line:
                key, value = line.split(": ", 1)
                fields[key] = value
        if fields.get("Package"):
            name = fields["Package"]
            if name in result:
                raise ValueError(f"duplicate IPK index entry: {name}")
            result[name] = (fields["Version"], fields["SHA256sum"])
    return result


def apk_index(data, apk):
    with tempfile.NamedTemporaryFile(suffix=".adb") as index:
        index.write(data)
        index.flush()
        output = subprocess.check_output([str(apk), "--allow-untrusted", "adbdump", "--format", "json", index.name], text=True)
    result = {}
    for package in json.loads(output)["packages"]:
        name = package["name"]
        if name in result:
            raise ValueError(f"duplicate APK index entry: {name}")
        result[name] = (package["version"], package["hashes"])
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--remote", default="root@merlin.koolcenter.com")
    parser.add_argument("--port", type=int, default=2233)
    args = parser.parse_args()
    manifest = json.loads((args.snapshot / "snapshot.json").read_text())["feeds"]
    apk = args.sdk / "staging_dir/host/bin/apk"
    checked = 0
    for kind, arch, direct_feed, _ in FEEDS:
        key = f"{kind}/{arch}/{direct_feed}"
        records = manifest[key]
        legacy_feed = "nas" if arch != "all" else "nas_luci"
        namespace = "repo" if kind == "ipk" else "repo-apk"
        suffix = "Packages" if kind == "ipk" else "packages.adb"
        root = f"/{namespace}/{arch}"
        old = fetch(f"{root}/{legacy_feed}/{suffix}")
        new = fetch(f"{root}/{direct_feed}/{suffix}")
        parse = ipk_index if kind == "ipk" else lambda data: apk_index(data, apk)
        old_entries, new_entries = parse(old), parse(new)
        selected = {record["name"] for record in records}
        old_selected = {name: value for name, value in old_entries.items() if name in selected}
        new_selected = {name: value for name, value in new_entries.items() if name in selected}
        if old_selected != new_selected or len(old_selected) != len(records):
            raise ValueError(f"{key}: old and new indexes differ for selected packages")
        directory = f"/home/openwrt-store/{namespace}/{arch}/{legacy_feed}"
        filenames = [record["filename"] for record in records]
        command = "cd " + shlex.quote(directory) + " && sha256sum " + " ".join(map(shlex.quote, filenames))
        output = subprocess.check_output(["ssh", "-o", "BatchMode=yes", "-p", str(args.port), args.remote, command], text=True)
        actual_hashes = dict(line.split(None, 1)[::-1] for line in output.splitlines())
        for record in records:
            if actual_hashes.get(record["filename"]) != record["sha256"]:
                raise ValueError(f"{key}: legacy file differs: {record['filename']}")
        checked += len(records)
    print(f"old and new indexes and exact files agree for {checked} packages")


if __name__ == "__main__":
    main()
