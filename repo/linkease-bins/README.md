# LinkEase direct feed contract

`contract.json` assigns the binary outputs of 17 selected `istoreos-app-hub/apps`
directories to an architecture feed or the shared noarch feed. It lists 50
binary names. The current `istore-repo` tree contains 47 of those names in both
IPK and APK form; `dsh-native`, `dsh-docker`, and `quickstart-netpolicy` are
present in source but have not yet appeared in this repository's current tree.

The `arch` classification follows the existing feed location and build target,
not the package's declared `Architecture`. Some target-specific LinkEase
packages declare `all` but contain different x86 and ARM payloads. Never merge
their two builds into a single `all` artifact.

`app-meta-*` packages remain in the separate `all/meta` feed. `bubblewrap` is a
third-party dependency under `kaiplus` and remains with the regular Actions
packages. The legacy-only packages in the contract remain available for older
installations until their source and ownership are resolved.

When a staged package differs byte-for-byte from the previous snapshot,
`publish.py prepare` requires a new package version. Replacing different bytes
under the same version can leave existing clients on a cached old package.

Audit source coverage and the existing repository tree with:

```sh
python3 repo/linkease-bins/audit.py --hub /path/to/istoreos-app-hub/apps
```

`baseline.py` verifies the three legacy IPK and three legacy APK feed indexes
through both public domains. The dated JSON file records the starting state.
The public IPK key previously served at `/repo/key-build.pub` did not match the
signing key used for the indexes. The public key was derived from the existing
GitHub Actions secret without publishing the private key, then corrected on the
server and in this repository. The `istore` source also needs to ship this key
in future `luci-app-store` packages.

## Direct publisher

The build host keeps the SDK mini tools and the existing signing keys in
`/mnt/sata1-1/istoreos-build/linkease-bins/.tools` and `.keys` (private directory,
mode 0700). The keys were transferred once using an encrypted artifact; the
handoff workflows and certificate are removed after verification. Neither
private key is stored in Git.

Stage locally built packages under `staging/<release>/ipk/{x86_64,aarch64_cortex-a53,all}`
and `staging/<release>/apk/{x86_64,aarch64_generic,all}`. Each directory contains
only its package files. `publish.py` reads package metadata, enforces the
contract, replaces older versions by package name, and signs six indexes. A
package with declared architecture `all` may still belong to a target-specific
feed when the build differs by target.

```sh
python3 bin/publish.py prepare \
  --staging staging/RELEASE --previous snapshots/PREVIOUS \
  --output snapshots/RELEASE --sdk .tools/sdk --keys .keys
python3 bin/publish.py upload --snapshot snapshots/RELEASE --release-id RELEASE
python3 bin/verify.py --snapshot snapshots/RELEASE --sdk .tools/sdk --keys .keys
```

Run these commands from `/mnt/sata1-1/istoreos-build/linkease-bins`. The first
release omits `--previous`; the existing `istore-repo` artifacts were staged
once with `seed.py` to test the cutover. `upload` transfers a complete snapshot
to versioned server directories and switches the six public symlinks only after
every file checksum passes. Release IDs are immutable; rerunning an upload
accepts identical files and rejects changed files. `activate --release-id ID`
reselects an earlier complete release for rollback.

## Legacy compatibility during the transition

The six direct feeds are the source of truth for the selected package names.
Older clients can still use `nas` and `nas_luci`: `mirror_legacy.py` copies the
same binaries from a verified direct snapshot into a dedicated sparse checkout
of `istore-repo` main, removes older versions by package metadata, and pushes a
release branch. Merge it into protected `main` after review. The existing
`ci.yml` then indexes, signs, and uploads those old
feeds. It does not compile these binaries. Other packages follow the existing
Actions path.

```sh
python3 bin/bootstrap_mirror.py --repo legacy-mirror \
  --borrow-from /mnt/sata1-1/istoreos-build/istore-repo
python3 bin/mirror_legacy.py --snapshot snapshots/RELEASE \
  --repo legacy-mirror --sdk .tools/sdk --release-id RELEASE --push
```

Wait for the resulting `ci.yml` run to succeed, then compare versions and
checksums of the selected packages in old and new feeds before declaring a
release complete. `ci-pending.yml` rejects selected packages arriving through
the unrelated `pending` import route. The mirror script refuses a dirty
checkout and never force-pushes. The build host cannot push directly to the
protected main branch. Keep the old feed mirror active for as long as
supported clients rely on fixed legacy URLs.

## Gradual ownership rollout

`migration.json` is the rollout switch. Its four batches contain each of the 17
apps once. Increase `active_batches` one step at a time after validating the
direct snapshot and legacy mirror. `ci-pending.yml` rejects artifacts for active
apps by their embedded package name. Inactive apps may still arrive through
the existing Actions route until their batch is activated. This changes who
publishes the next version; it does not add duplicate package sources to
clients. The current `isfeeds.conf` keeps legacy `nas` and `nas_luci` URLs so
installed clients remain on their familiar feed throughout the transition.

```sh
python3 bin/rollout.py --snapshot snapshots/RELEASE
python3 bin/verify.py --snapshot snapshots/RELEASE --sdk .tools/sdk --keys .keys
python3 bin/verify_compat.py --snapshot snapshots/RELEASE --sdk .tools/sdk
```

The source defines `dsh-native`, `dsh-docker`, and `quickstart-netpolicy`, but
none is present in the current published repository. They stay in the contract
for future locally built releases and appear in `not_yet_published`; remove a
name from that list when both IPK and APK outputs are first promoted.
