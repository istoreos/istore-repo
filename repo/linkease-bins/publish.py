#!/usr/bin/env python3
"""Prepare and publish the six LinkEase feeds from locally built IPKs and APKs."""

import argparse
import fcntl
import gzip
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

FEEDS = (
    ("ipk", "x86_64", "linkease-bin", "arch"),
    ("ipk", "aarch64_cortex-a53", "linkease-bin", "arch"),
    ("ipk", "all", "linkease-noarch", "noarch"),
    ("apk", "x86_64", "linkease-bin", "arch"),
    ("apk", "aarch64_generic", "linkease-bin", "arch"),
    ("apk", "all", "linkease-noarch", "noarch"),
)
RELEASE_ID = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
REMOTE_SCRIPT = r'''
import fcntl, os, pathlib, sys
release_id = sys.argv[1]
feeds = (
    ('repo', 'x86_64', 'linkease-bin'),
    ('repo', 'aarch64_cortex-a53', 'linkease-bin'),
    ('repo', 'all', 'linkease-noarch'),
    ('repo-apk', 'x86_64', 'linkease-bin'),
    ('repo-apk', 'aarch64_generic', 'linkease-bin'),
    ('repo-apk', 'all', 'linkease-noarch'),
)
root = pathlib.Path('/home/openwrt-store')
lock = open(root / 'shared/linkease-feed.lock', 'a+')
fcntl.flock(lock, fcntl.LOCK_EX)
switches = []
for namespace, arch, feed in feeds:
    parent = root / namespace / arch
    release = parent / ('.' + feed + '-releases') / release_id
    link = parent / feed
    if not release.is_dir():
        raise SystemExit(f'missing staged release: {release}')
    if link.exists() and not link.is_symlink():
        raise SystemExit(f'refusing to replace a real directory: {link}')
    old = os.readlink(link) if link.is_symlink() else None
    switches.append((link, release, old))
changed = []
try:
    for link, release, old in switches:
        temporary = link.with_name('.' + link.name + '.next-' + release_id)
        if temporary.exists() or temporary.is_symlink():
            temporary.unlink()
        os.symlink(os.path.relpath(release, link.parent), temporary)
        os.replace(temporary, link)
        changed.append((link, old))
except Exception:
    for link, old in reversed(changed):
        if old is None:
            link.unlink()
        else:
            temporary = link.with_name('.' + link.name + '.rollback-' + release_id)
            os.symlink(old, temporary)
            os.replace(temporary, link)
    raise
print('activated', release_id, 'for', len(changed), 'feeds')
'''


def run(argv, **kwargs):
    return subprocess.run(argv, check=True, **kwargs)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ipk_info(path):
    with tarfile.open(path, "r:*") as outer:
        control_archive = next((m for m in outer if m.name.lstrip("./") == "control.tar.gz"), None)
        if control_archive is None:
            raise ValueError(f"{path}: missing control.tar.gz")
        data = outer.extractfile(control_archive).read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as inner:
        control = next((m for m in inner if m.name.lstrip("./") == "control"), None)
        if control is None:
            raise ValueError(f"{path}: missing control")
        text = inner.extractfile(control).read().decode("utf-8", "replace")
    fields = {}
    for line in text.splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            fields[key] = value
    return {"name": fields["Package"], "version": fields["Version"], "arch": fields["Architecture"]}


def apk_info(path, apk):
    output = subprocess.check_output([str(apk), "adbdump", "--format", "json", "--allow-untrusted", str(path)], text=True)
    info = json.loads(output)["info"]
    return {"name": info["name"], "version": info["version"], "arch": info["arch"]}


def read_info(path, kind, apk):
    return ipk_info(path) if kind == "ipk" else apk_info(path, apk)


def validate(path, kind, arch, route, names, apk):
    if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"not a regular nonempty package: {path}")
    info = read_info(path, kind, apk)
    name, version, declared_arch = info["name"], info["version"], info["arch"]
    if name not in names[route]:
        raise ValueError(f"{path}: {name} is not allowed in {route} feed")
    if kind == "ipk":
        if path.name != f"{name}_{version}_{declared_arch}.ipk":
            raise ValueError(f"{path}: filename differs from control metadata")
        allowed_arch = {"all", "noarch"} if route == "noarch" else {arch, "all", "noarch"}
    else:
        if path.name != f"{name}-{version}.apk":
            raise ValueError(f"{path}: filename differs from APK metadata")
        allowed_arch = {"noarch", "all"} if route == "noarch" else {arch, "noarch", "all"}
    if declared_arch not in allowed_arch:
        raise ValueError(f"{path}: declared architecture {declared_arch} does not fit {arch}")
    return info


def index_ipk(feed, sdk, keys):
    script = sdk / "scripts/ipkg-make-index.sh"
    mkhash = sdk / "staging_dir/host/bin/mkhash"
    usign = sdk / "staging_dir/host/bin/usign"
    env = dict(os.environ, MKHASH=str(mkhash))
    with (feed / "Packages.manifest").open("wb") as output:
        run([str(script), "."], cwd=feed, env=env, stdout=output, stderr=subprocess.DEVNULL)
    excluded = ("Maintainer:", "LicenseFiles:", "Source:", "SourceName:", "Require:", "SourceDateEpoch:")
    manifest = (feed / "Packages.manifest").read_text()
    packages = "\n".join(line for line in manifest.splitlines() if not line.startswith(excluded)) + "\n"
    if (64 + len(packages.encode())) % 128 in (110, 111):
        packages += "\n\n"
    (feed / "Packages").write_text(packages)
    with (feed / "Packages.gz").open("wb") as output:
        with gzip.GzipFile(fileobj=output, mode="wb", compresslevel=9, mtime=0, filename="") as zipped:
            zipped.write(packages.encode())
    run([str(usign), "-S", "-m", "Packages", "-s", str(keys / "key-build")], cwd=feed)
    run([str(usign), "-V", "-q", "-m", "Packages", "-p", str(keys / "key-build.pub")], cwd=feed)


def index_apk(feed, sdk, keys):
    apk = sdk / "staging_dir/host/bin/apk"
    packages = sorted(path.name for path in feed.glob("*.apk"))
    run([str(apk), "mkndx", "--root", str(feed), "--keys-dir", str(keys), "--allow-untrusted",
         "--sign", str(keys / "private-key.pem"), "--output", "packages.adb", *packages], cwd=feed)
    run([str(apk), "--keys-dir", str(keys), "verify", "packages.adb"], cwd=feed, stdout=subprocess.DEVNULL)


def package_names(contract):
    names = {"arch": set(), "noarch": set()}
    for routes in contract["apps"].values():
        for route in names:
            for name in routes[route]:
                if name in names["arch"] or name in names["noarch"]:
                    raise ValueError(f"duplicate contract package: {name}")
                names[route].add(name)
    return names


def check_replacement(name, old_version, old_hash, new_version, new_hash):
    if old_version == new_version and old_hash != new_hash:
        raise ValueError(
            f"{name}: package bytes changed without a version change ({new_version})"
        )


def prepare(args):
    contract = json.loads(Path(__file__).with_name("contract.json").read_text())
    names = package_names(contract)
    apk = args.sdk / "staging_dir/host/bin/apk"
    if args.output.exists():
        raise ValueError(f"output already exists: {args.output}")
    args.output.mkdir(parents=True)
    report = {"schema_version": 1, "feeds": {}}
    for kind, arch, feedname, route in FEEDS:
        source = args.staging / kind / arch
        target = args.output / kind / arch / feedname
        previous = args.previous / kind / arch / feedname if args.previous else None
        target.mkdir(parents=True)
        if previous and previous.is_dir():
            for old in previous.glob("*." + kind):
                validate(old, kind, arch, route, names, apk)
                shutil.copy2(old, target / old.name)
        staged = {}
        if source.is_dir():
            for item in sorted(source.iterdir()):
                if item.suffix != "." + kind:
                    raise ValueError(f"unexpected file in staging: {item}")
                info = validate(item, kind, arch, route, names, apk)
                if info["name"] in staged:
                    raise ValueError(f"two staged versions of {info['name']} in {source}")
                staged[info["name"]] = item
        for name, item in staged.items():
            new_info = read_info(item, kind, apk)
            new_hash = sha256(item)
            for old in target.glob("*." + kind):
                old_info = read_info(old, kind, apk)
                if old_info["name"] == name:
                    check_replacement(name, old_info["version"], sha256(old),
                                      new_info["version"], new_hash)
                    old.unlink()
            shutil.copy2(item, target / item.name)
        packages = sorted(target.glob("*." + kind))
        if not packages:
            raise ValueError(f"empty feed: {target}")
        records = []
        seen = set()
        for package in packages:
            info = validate(package, kind, arch, route, names, apk)
            if info["name"] in seen:
                raise ValueError(f"duplicate package name in {target}: {info['name']}")
            seen.add(info["name"])
            records.append({**info, "filename": package.name, "sha256": sha256(package)})
        if kind == "ipk":
            index_ipk(target, args.sdk, args.keys)
        else:
            index_apk(target, args.sdk, args.keys)
        checksum_lines = [f"{sha256(path)}  {path.name}" for path in sorted(target.iterdir()) if path.is_file()]
        (target / "SHA256SUMS").write_text("\n".join(checksum_lines) + "\n")
        report["feeds"][f"{kind}/{arch}/{feedname}"] = records
    (args.output / "snapshot.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"prepared {len(report['feeds'])} feeds and {sum(map(len, report['feeds'].values()))} package files")


def remote_spec(kind, arch, feedname, release_id):
    root = "repo" if kind == "ipk" else "repo-apk"
    return f"/home/openwrt-store/{root}/{arch}/.{feedname}-releases/{release_id}"


def ssh_args(args):
    return ["ssh", "-o", "BatchMode=yes", "-p", str(args.port), args.remote]


def activate(args):
    if not RELEASE_ID.fullmatch(args.release_id):
        raise ValueError("invalid release ID")
    run(ssh_args(args) + ["python3", "-", args.release_id], input=REMOTE_SCRIPT, text=True)


def upload(args):
    if not RELEASE_ID.fullmatch(args.release_id):
        raise ValueError("invalid release ID")
    lockpath = Path(__file__).resolve().parent.parent / ".publish.lock"
    with lockpath.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for kind, arch, feedname, _ in FEEDS:
            source = args.snapshot / kind / arch / feedname
            local_manifest = source / "SHA256SUMS"
            if not local_manifest.is_file():
                raise ValueError(f"not a prepared feed: {source}")
            destination = remote_spec(kind, arch, feedname, args.release_id)
            existence = subprocess.run(ssh_args(args) + ["test", "-e", destination])
            if existence.returncode not in (0, 1):
                raise ValueError(f"cannot inspect remote release: {destination}")
            if existence.returncode == 0:
                command = f"cd {shlex.quote(destination)} && sha256sum -c SHA256SUMS >/dev/null && sha256sum SHA256SUMS"
                remote_hash = subprocess.check_output(ssh_args(args) + [command], text=True).split()[0]
                if remote_hash != sha256(local_manifest):
                    raise ValueError(f"release ID already contains different files: {destination}")
                continue
            run(ssh_args(args) + ["mkdir", "-p", destination])
            run(["rsync", "-a", "-e", f"ssh -o BatchMode=yes -p {args.port}", "--",
                 str(source) + "/", args.remote + ":" + destination + "/"])
            command = f"cd {shlex.quote(destination)} && sha256sum -c SHA256SUMS >/dev/null"
            run(ssh_args(args) + [command])
        activate(args)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_command = sub.add_parser("prepare")
    prepare_command.add_argument("--staging", type=Path, required=True)
    prepare_command.add_argument("--previous", type=Path)
    prepare_command.add_argument("--output", type=Path, required=True)
    prepare_command.add_argument("--sdk", type=Path, required=True)
    prepare_command.add_argument("--keys", type=Path, required=True)
    for command in ("upload", "activate"):
        item = sub.add_parser(command)
        item.add_argument("--release-id", required=True)
        item.add_argument("--remote", default="root@merlin.koolcenter.com")
        item.add_argument("--port", type=int, default=2233)
        if command == "upload":
            item.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        args.staging = args.staging.resolve()
        args.previous = args.previous.resolve() if args.previous else None
        args.output = args.output.resolve()
        args.sdk = args.sdk.resolve()
        args.keys = args.keys.resolve()
        prepare(args)
    elif args.command == "upload":
        args.snapshot = args.snapshot.resolve()
        upload(args)
    else:
        activate(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, KeyError) as error:
        print(f"publish failed: {error}", file=sys.stderr)
        sys.exit(1)
