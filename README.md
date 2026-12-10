# MacGacha Wine

Pinned source inputs and reproducible build scripts for the MacGacha Wine runtime on Apple Silicon. The build starts from the official Wine 11.22 archive, applies the recorded compatibility delta and uses checksum-pinned dependencies. It does not depend on an installed MacGacha runtime.

See `compat/wine/README.md` for source locks, patch inventory and compatibility policy. `compat/dock-icon/` contains the separate opt-in Dock icon patch. Third-party source archives are fetched or supplied according to the locks; they are not committed here.

## Build

```sh
python3 -I scripts/build-wine.py OUTPUT --cache CACHE --dependencies DEPENDENCIES \
  --runtime-lock compat/wine/source-runtime-11.22.lock.json \
  --bison DEPENDENCIES/tools/bin/bison
```

`DEPENDENCIES` is a prepared dependency tree from `scripts/build-wine-dependencies.py`. The build requires Apple Silicon macOS, Xcode, the pinned toolchain inputs and sufficient free space. Read `compat/wine/DEPENDENCIES.md` before building. A full runtime build and release artifact have not yet been qualified from this standalone repository.

## Checks

```sh
python3 -I scripts/test-wine-build.py
python3 -I scripts/test-wine-source-preparation.py
python3 -I scripts/test-wine-dependency-build.py
```

CI runs these offline checks plus `test-prepare-wine-release.py` on every push and pull request. The manual `Wine candidate` workflow builds two independent candidates offline, compares them and uploads only build evidence by default. The opt-in draft step can attach the archive and complete sources after verifying the qualified digest. The workflow never publishes a release. Tests that compile probes against Wine require a prepared source tree as their argument. Releases will be published here separately from MacGacha application releases after a full build, dependency audit and game qualification.

For the Wine 11.22 refresh-rate checks, including the opt-in probe of the Wine primary display, see [the Wine compatibility notes](compat/wine/README.md#wine-1122-keeps-the-macos-refresh-rate).

## License

MacGacha's build scripts and patches retain their existing GPL-3.0-only headers, `LICENSE` and `NOTICE`. Wine source and third-party dependencies keep their upstream licenses and notices as described in `compat/wine/`.
