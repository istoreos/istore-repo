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
