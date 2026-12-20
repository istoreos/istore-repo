#!/usr/bin/env python3
"""Verify published direct feeds, signatures, package lists, and HTTP access."""

import argparse
import gzip
import hashlib
import json
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from publish import FEEDS

BASES = ("https://istore.linkease.com", "https://istore.istoreos.com")


def get(url, method="GET"):
    with urllib.request.urlopen(urllib.request.Request(url, method=method), timeout=30) as response:
        if response.status != 200:
            raise ValueError(f"{url}: HTTP {response.status}")
        return response.read() if method == "GET" else dict(response.headers)


def index_ipk(data):
    records = {}
    for block in data.decode().strip().split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if ": " in line:
                key, value = line.split(": ", 1)
                fields[key] = value
        if fields.get("Package"):
            records[fields["Package"]] = (fields["Version"], fields["Filename"])
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--keys", type=Path, required=True)
    args = parser.parse_args()
    args.snapshot = args.snapshot.resolve()
    args.sdk = args.sdk.resolve()
    args.keys = args.keys.resolve()
    manifest = json.loads((args.snapshot / "snapshot.json").read_text())["feeds"]
    usign = args.sdk / "staging_dir/host/bin/usign"
    apk = args.sdk / "staging_dir/host/bin/apk"
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for kind, arch, feed, _ in FEEDS:
            key = f"{kind}/{arch}/{feed}"
            records = manifest[key]
            prefix = ("/repo/" if kind == "ipk" else "/repo-apk/") + arch + "/" + feed + "/"
            filename = "Packages" if kind == "ipk" else "packages.adb"
            contents = [get(base + prefix + filename) for base in BASES]
            if contents[0] != contents[1]:
                raise ValueError(f"{key}: domains returned different indexes")
            index = contents[0]
            (work / filename).write_bytes(index)
            if kind == "ipk":
                signature = get(BASES[0] + prefix + "Packages.sig")
                zipped = get(BASES[0] + prefix + "Packages.gz")
                if gzip.decompress(zipped) != index:
                    raise ValueError(f"{key}: Packages.gz differs from Packages")
                (work / "Packages.sig").write_bytes(signature)
                subprocess.run([str(usign), "-V", "-q", "-m", str(work / filename),
                                "-p", str(args.keys / "key-build.pub"), "-x", str(work / "Packages.sig")], check=True)
                actual = index_ipk(index)
                expected = {entry["name"]: (entry["version"], entry["filename"]) for entry in records}
            else:
                subprocess.run([str(apk), "--keys-dir", str(args.keys), "verify", str(work / filename)],
                               check=True, stdout=subprocess.DEVNULL)
                output = subprocess.check_output([str(apk), "--keys-dir", str(args.keys),
                                                  "adbdump", "--format", "json", str(work / filename)], text=True)
                actual = {entry["name"]: entry["version"] for entry in json.loads(output)["packages"]}
                expected = {entry["name"]: entry["version"] for entry in records}
            if actual != expected:
                raise ValueError(f"{key}: index entries differ from prepared snapshot")
            for entry in records:
                url = BASES[0] + prefix + entry["filename"]
                headers = get(url, method="HEAD")
                local = args.snapshot / key / entry["filename"]
                if int(headers["Content-Length"]) != local.stat().st_size:
                    raise ValueError(f"{url}: HTTP size differs")
            sample = min(records, key=lambda entry: (args.snapshot / key / entry["filename"]).stat().st_size)
            fetched = get(BASES[0] + prefix + sample["filename"])
            if hashlib.sha256(fetched).hexdigest() != sample["sha256"]:
                raise ValueError(f"{key}: downloaded sample checksum differs")
            result[key] = len(records)
    print(json.dumps({"verified_feeds": result, "package_urls_checked": sum(result.values())}, indent=2))


if __name__ == "__main__":
    main()
