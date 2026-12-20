#!/usr/bin/env python3
"""Mirror a signed direct-feed snapshot into istore-repo's legacy bin feeds."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from publish import FEEDS, RELEASE_ID, package_names, read_info, sha256, validate


def git(repo, *args, capture=False):
    result = subprocess.run(["git", "-C", str(repo), *args], check=True,
                            text=True, capture_output=capture)
    return result.stdout if capture else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--no-fetch", action="store_true")
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    if not RELEASE_ID.fullmatch(args.release_id):
        raise SystemExit("invalid release ID")
    if git(args.repo, "branch", "--show-current", capture=True).strip() != "main":
        raise SystemExit("legacy mirror must be on its dedicated main checkout")
    if git(args.repo, "status", "--porcelain", capture=True).strip():
        raise SystemExit("legacy mirror checkout is not clean")
    if not args.no_fetch:
        git(args.repo, "fetch", "origin", "main")
        git(args.repo, "merge", "--ff-only", "origin/main")
    contract = json.loads(Path(__file__).with_name("contract.json").read_text())
    names = package_names(contract)
    manifest = json.loads((args.snapshot / "snapshot.json").read_text())["feeds"]
    apk = args.sdk / "staging_dir/host/bin/apk"
    for kind, arch, _, route in FEEDS:
        direct_feed = "linkease-bin" if route == "arch" else "linkease-noarch"
        key = f"{kind}/{arch}/{direct_feed}"
        source = args.snapshot / key
        legacy_feed = "nas" if route == "arch" else "nas_luci"
        target = args.repo / "bin" / ("packages" if kind == "ipk" else "apks") / arch / legacy_feed
        if not target.is_dir():
            raise SystemExit(f"legacy feed missing: {target}")
        expected = {item["name"]: item for item in manifest[key]}
        for package in target.glob("*." + kind):
            info = read_info(package, kind, apk)
            if info["name"] not in names[route]:
                continue
            if info["name"] not in expected:
                raise SystemExit(f"{package}: direct snapshot is missing this legacy package")
            item = expected[info["name"]]
            if package.name != item["filename"] or sha256(package) != item["sha256"]:
                package.unlink()
        for item in manifest[key]:
            package = source / item["filename"]
            validate(package, kind, arch, route, names, apk)
            if sha256(package) != item["sha256"]:
                raise SystemExit(f"direct snapshot changed: {package}")
            destination = target / package.name
            if not destination.exists() or sha256(destination) != item["sha256"]:
                shutil.copy2(package, destination)
        relative = target.relative_to(args.repo)
        git(args.repo, "add", "-A", "--", str(relative))
    git(args.repo, "diff", "--cached", "--check")
    changed = git(args.repo, "diff", "--cached", "--name-only", capture=True).splitlines()
    if not changed:
        print("legacy mirror already matches direct snapshot")
        return
    if args.push:
        git(args.repo, "commit", "-m", f"Mirror LinkEase direct release {args.release_id} for legacy feeds")
        branch = f"release/{args.release_id}"
        git(args.repo, "push", "origin", f"HEAD:refs/heads/{branch}")
        print("pushed legacy mirror branch", branch,
              git(args.repo, "rev-parse", "HEAD", capture=True).strip())
    else:
        print("staged legacy mirror changes:")
        print("\n".join(changed))


if __name__ == "__main__":
    main()
