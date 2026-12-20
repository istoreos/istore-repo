#!/usr/bin/env python3
"""Verify the six legacy feeds through the public repository URLs."""

import argparse
import gzip
import hashlib
import json
import subprocess
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

LEGACY_BASE = "https://istore.linkease.com"
CURRENT_BASE = "https://istore.istoreos.com"
IPK_FEEDS = ("x86_64/nas", "aarch64_cortex-a53/nas", "all/nas_luci")
APK_FEEDS = ("x86_64/nas", "aarch64_generic/nas", "all/nas_luci")


def fetch(path):
    with urllib.request.urlopen(LEGACY_BASE + path, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError(f"{path}: HTTP {response.status}")
        old = response.read()
    with urllib.request.urlopen(CURRENT_BASE + path, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError(f"{path}: current HTTP {response.status}")
        new = response.read()
    if old != new:
        raise RuntimeError(f"{path}: old and current domains differ")
    return old


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--usign", type=Path, required=True)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--ipk-public-key", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {"checked_at": datetime.now(timezone.utc).isoformat(), "feeds": {}, "public_keys": {}}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        key = fetch("/repo/key-build.pub")
        apk_key = fetch("/repo-apk/istore-apk.pem")
        result["public_keys"] = {
            "served_ipk_sha256": digest(key),
            "signing_ipk_sha256": digest(args.ipk_public_key.read_bytes()),
            "served_apk_sha256": digest(apk_key),
        }
        keys = root / "keys"
        keys.mkdir()
        (keys / "istore-apk.pem").write_bytes(apk_key)
        for feed in IPK_FEEDS:
            base = "/repo/" + feed + "/"
            packages = fetch(base + "Packages")
            zipped = fetch(base + "Packages.gz")
            signature = fetch(base + "Packages.sig")
            if gzip.decompress(zipped) != packages:
                raise RuntimeError(f"{feed}: Packages.gz differs from Packages")
            message_path = root / "Packages"
            signature_path = root / "Packages.sig"
            message_path.write_bytes(packages)
            signature_path.write_bytes(signature)
            subprocess.run(
                [str(args.usign), "-V", "-q", "-m", str(message_path), "-p", str(args.ipk_public_key), "-x", str(signature_path)],
                check=True,
            )
            result["feeds"]["ipk/" + feed] = {
                "packages": packages.count(b"\nPackage: ") + int(packages.startswith(b"Package: ")),
                "index_sha256": digest(packages),
                "signature_sha256": digest(signature),
                "signature_valid": True,
            }
        for feed in APK_FEEDS:
            base = "/repo-apk/" + feed + "/"
            index = fetch(base + "packages.adb")
            index_path = root / "packages.adb"
            index_path.write_bytes(index)
            subprocess.run([str(args.apk), "--keys-dir", str(keys), "verify", str(index_path)], check=True, stdout=subprocess.DEVNULL)
            result["feeds"]["apk/" + feed] = {
                "index_sha256": digest(index),
                "signature_valid": True,
            }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"verified {len(result['feeds'])} legacy feeds; report: {args.output}")


if __name__ == "__main__":
    main()
