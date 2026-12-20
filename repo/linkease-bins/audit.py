#!/usr/bin/env python3
"""Check the direct-feed contract against app sources and the current repository tree."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

NAME = re.compile(r"^[a-z0-9][a-z0-9+.-]*$")
BUILD = re.compile(r"\$\(call BuildPackage,([a-z0-9+.-]+)\)")
PKG_NAME = re.compile(r"^PKG_NAME\s*:?=\s*([^\s#]+)", re.MULTILINE)


def source_packages(app_dir: Path):
    found = set()
    translations = set()
    for makefile in sorted(app_dir.glob("*/Makefile")):
        package_dir = makefile.parent
        if package_dir.name.startswith("app-meta-"):
            continue
        body = makefile.read_text(errors="replace")
        pkgname = PKG_NAME.search(body)
        pkgname = pkgname.group(1) if pkgname else package_dir.name
        builds = BUILD.findall(body)
        if builds or "$(call BuildPackage,$(PKG_NAME))" in body:
            found.update(builds)
            if "$(call BuildPackage,$(PKG_NAME))" in body:
                found.add(pkgname)
        else:
            found.add(package_dir.name)
        if package_dir.name.startswith(("luci-app-", "luci-lib-")) and list(package_dir.glob("po/*/*.po")):
            translations.add("luci-i18n-" + package_dir.name.split("-", 2)[2] + "-")
    return found, translations


def git_packages(repo: Path):
    paths = subprocess.check_output(
        ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", "HEAD", "bin"], text=True
    ).splitlines()
    result = {}
    apks = []
    for path in paths:
        parts = path.split("/")
        if len(parts) != 5 or parts[0] != "bin":
            continue
        if parts[1] == "packages" and path.endswith(".ipk"):
            name = parts[4].split("_", 1)[0]
        elif parts[1] == "apks" and path.endswith(".apk"):
            apks.append(path)
            continue
        else:
            continue
        result.setdefault(name, []).append(path)
    return result, apks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hub", type=Path, required=True, help="istoreos-app-hub/apps")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    contract = json.loads(Path(__file__).with_name("contract.json").read_text())
    apps = contract["apps"]
    all_allowed = {name for routes in apps.values() for name in routes["arch"] + routes["noarch"]}
    errors = []
    names = {}
    published, apk_paths = git_packages(args.repo)
    report = {"apps": {}, "source_exceptions": contract["source_exceptions"], "legacy_only": contract["legacy_only"]}
    if len(apps) != 17:
        errors.append(f"expected 17 selected apps, found {len(apps)}")
    for app, routes in apps.items():
        app_dir = args.hub / app
        if not app_dir.is_dir():
            errors.append(f"missing source directory: {app_dir}")
            continue
        allowed = set(routes["arch"] + routes["noarch"])
        for route in ("arch", "noarch"):
            for name in routes[route]:
                if not NAME.fullmatch(name):
                    errors.append(f"invalid package name: {name}")
                if name in names:
                    errors.append(f"{name} belongs to both {names[name]} and {app}")
                names[name] = app
        source, translations = source_packages(app_dir)
        unclassified = source - allowed - set(contract["source_exceptions"])
        if unclassified:
            errors.append(f"{app}: unclassified source packages: {sorted(unclassified)}")
        for prefix in translations:
            if not any(name.startswith(prefix) for name in allowed):
                errors.append(f"{app}: translation packages missing for {prefix}")
        for name in allowed:
            if name not in source and not any(name.startswith(prefix) for prefix in translations):
                errors.append(f"{app}: {name} has no source Makefile or translation catalog")
        current = {}
        current_apk = {}
        for name in allowed:
            paths = published.get(name, [])
            current[name] = paths
            for path in paths:
                parts = path.split("/")
                expected = "nas_luci" if name in routes["noarch"] else "nas"
                if parts[3] != expected or (expected == "nas_luci" and parts[2] != "all") or (expected == "nas" and parts[2] not in ("x86_64", "aarch64_cortex-a53")):
                    errors.append(f"{name}: unexpected legacy location {path}")
            apk_matches = [path for path in apk_paths if path.rsplit("/", 1)[1].startswith(name + "-")]
            # A package may prefix another package (kai and kai-agent, for example).
            apk_matches = [path for path in apk_matches if not any(path.rsplit("/", 1)[1].startswith(other + "-") for other in all_allowed if len(other) > len(name) and other.startswith(name + "-"))]
            current_apk[name] = apk_matches
            for path in apk_matches:
                parts = path.split("/")
                expected = "nas_luci" if name in routes["noarch"] else "nas"
                if parts[3] != expected or (expected == "nas_luci" and parts[2] != "all") or (expected == "nas" and parts[2] not in ("x86_64", "aarch64_generic")):
                    errors.append(f"{name}: unexpected APK legacy location {path}")
        report["apps"][app] = {"arch": routes["arch"], "noarch": routes["noarch"], "current_ipk_paths": current, "current_apk_paths": current_apk}
    report["errors"] = errors
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
