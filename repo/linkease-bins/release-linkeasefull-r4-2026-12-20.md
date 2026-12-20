# LinkEaseFull r4 release evidence (2026-12-20)

## Build and publication

- Source: `nas-packages-luci` branch `release/linkeasefull-direct-r4-20261220`, commit `e5cd21b`.
- Builder: `openwrt-sdk-builder` commit `3571d1d`, jobs `linkeasefull-r4-arm64-20261220-01` and `linkeasefull-r4-x64-20261220-01`.
- Both target builds produced identical `all` IPK and APK files. IPK SHA-256: `b71e9bc8b1ada21a3e5ff0b1f788f4dad090079714143e2f53f5fea48e4dfd04`; APK SHA-256: `b3a7eef0113653e19315054c0ce5eb5851a20c8a114635643cf980decbac3f83`.
- Build staging: `/mnt/sata1-1/istoreos-build/linkease-bins/staging/linkeasefull-r4-{arm64,x64}-20261220-01/` on `abc@192.168.9.54:2222`.
- Prepared snapshot: `/mnt/sata1-1/istoreos-build/linkease-bins/snapshots/linkeasefull-r4-20261220-01/`. It changes only the IPK and APK `luci-app-linkeasefull` entries from `1.0.0-r3` to `1.0.0-r4`; the other 138 package files match the initial snapshot.
- Six direct public feeds were activated as release `linkeasefull-r4-20261220-01`. `verify.py` checked both public domains, six signed indexes and 140 package URLs.
- The legacy mirror commit is `0704b6b`. [The existing iStore Upload workflow](https://github.com/istoreos/istore-repo/actions/runs/50607693017) succeeded. `verify_compat.py` found identical versions and file SHA-256 values for all 140 selected packages in direct and legacy feeds. `baseline.py` verified all six legacy index signatures; its report is `reports/baseline-after-linkeasefull-r4-20261220.json` on the build host.

## Client checks

- `root@192.168.30.7` (x86_64/IPK): `/bin/is-opkg update` and `/bin/is-opkg install luci-app-linkeasefull` installed `1.0.0-r4` and its dependencies from the existing `nas_luci` and `nas` URLs. Reinstalling non-whitelist `luci-lib-xterm 4.18.0` from the existing `store` feed succeeded. The downloaded r4 IPK SHA-256 matched the snapshot.
- `root@192.168.3.117` (aarch64_generic/APK): the same update and install commands installed `luci-app-linkeasefull 1.0.0-r4` and its dependencies. Installing non-whitelist `app-meta-linkeasefull 3.0.32-r8` from the existing `meta` feed succeeded. The downloaded r4 APK SHA-256 matched the snapshot.
- `apk fix --reinstall luci-lib-xterm` on the ARM device reported `APK unavailable, skipped` even though its old-feed package URL returned HTTP 200. This does not affect fresh installation tested through `app-meta-linkeasefull`; investigate APK reinstall semantics separately if that operation is required.
- The x86 device's existing `/etc/opkg/keys` lacks the current repository IPK signing key. Its `is-opkg` wrapper omits `check_signature`, so the installation path above succeeds, while strict system `opkg` signature verification is not yet covered. The public feed signature was verified independently. The updated key is in the `istore` source branch (`d487c3f`); a future `luci-app-store` release must deliver it to existing devices.
- This release proves the local build route for LinkEaseFull. Other selected package files in the direct snapshot were seeded from the prior repository; do not describe them as newly built by the local SDK pipeline until each receives its own versioned build and verification.

## Rollback reference

The prior direct snapshot is `initial-20261220`. On the build host, `python3 bin/publish.py activate --release-id initial-20261220` selects the prior direct feeds. Revert mirror commit `0704b6b` with a new Git commit and wait for `ci.yml` to restore the legacy indexes and files. Clients that already installed r4 require a new higher version to roll forward; changing only the feed index does not downgrade them.
