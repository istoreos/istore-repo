#!/usr/bin/env python3
"""Create a dedicated sparse checkout for syncing direct releases to old feeds."""

import argparse
import json
import subprocess
from pathlib import Path


def git(repo, *args, input_text=None):
    subprocess.run(["git", "-C", str(repo), *args], input=input_text, text=True, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--borrow-from", type=Path,
                        help="existing local checkout whose Git objects can be reused")
    parser.add_argument("--remote-url", default="git@github.com:istoreos/istore-repo.git")
    args = parser.parse_args()
    if args.repo.exists():
        raise SystemExit(f"refusing to replace existing mirror checkout: {args.repo}")
    contract = json.loads(Path(__file__).with_name("contract.json").read_text())
    patterns = []
    for kind, locations, separator in (
        ("packages", (("x86_64", "nas", "arch"),
                      ("aarch64_cortex-a53", "nas", "arch"),
                      ("all", "nas_luci", "noarch")), "_"),
        ("apks", (("x86_64", "nas", "arch"),
                  ("aarch64_generic", "nas", "arch"),
                  ("all", "nas_luci", "noarch")), "-"),
    ):
        extension = "ipk" if kind == "packages" else "apk"
        for arch, feed, route in locations:
            for routes in contract["apps"].values():
                for name in routes[route]:
                    patterns.append(f"/bin/{kind}/{arch}/{feed}/{name}{separator}*.{extension}")
    args.repo.mkdir(parents=True)
    git(args.repo, "init", "--initial-branch=main")
    git(args.repo, "remote", "add", "origin", args.remote_url)
    git(args.repo, "config", "user.name", "LinkEase Feed Publisher")
    git(args.repo, "config", "user.email", "linkease-feed@noreply.github.com")
    if args.borrow_from:
        source_objects = args.borrow_from.resolve() / ".git/objects"
        if not source_objects.is_dir():
            raise SystemExit(f"missing Git object directory: {source_objects}")
        alternates = args.repo / ".git/objects/info/alternates"
        alternates.write_text(str(source_objects) + "\n")
    git(args.repo, "sparse-checkout", "init", "--no-cone")
    git(args.repo, "sparse-checkout", "set", "--no-cone", "--stdin",
        input_text="\n".join(sorted(patterns)) + "\n")
    git(args.repo, "fetch", "--filter=blob:none", "origin", "main")
    git(args.repo, "checkout", "-B", "main", "FETCH_HEAD")
    print(f"prepared sparse legacy mirror with {len(patterns)} package patterns: {args.repo}")


if __name__ == "__main__":
    main()
