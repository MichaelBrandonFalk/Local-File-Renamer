# Sweet Suite Integration

- App ID: `local-file-renamer` (one edition; no variant).
- Manifest: https://michaelbrandonfalk.github.io/Local-File-Renamer/sweet-suite-release.json
- Canonical release version: `VERSION`, in MAJOR.MINOR.PATCH format. The app imports this same bundled file; no independently maintained UI/package version constant exists.
- Catalog verified against the public Sweet Suite `desktop/catalog.json`: macOS, Windows, Linux. Actual public package formats are Apple Silicon ZIP, Windows x64 portable EXE, Linux Mint amd64 DEB, and Linux x64 portable tar.gz.

## Installed Identity and Layout

| Platform | Identity / display name | Version detection |
| --- | --- | --- |
| macOS arm64 | CFBundleIdentifier **`Local File Renamer V1_12`**, preserved verbatim from the public v1.12 bundle and frozen for future builds; CFBundleDisplayName `Local File Renamer` | Info.plist CFBundleShortVersionString and CFBundleVersion are canonical versions. A matching sidecar is in `Contents/MacOS/app-version.json`, beside the executable. |
| Windows x64 | Portable executable, **not an installer**. OriginalFilename `local-file-renamer.exe`; ProductName/FileDescription `Local File Renamer`; InternalName `local-file-renamer` | PE ProductVersion/FileVersion strings are canonical; numeric versions use a fourth zero component. There is no uninstall registry key, installer GUID, DisplayName, or DisplayVersion to retain. No registry entries are created. A standalone downloadable EXE cannot include a separate file beside itself, so use its native PE metadata. |
| Linux Mint x64 | DEB Package **`local-file-renamer`**; desktop name `Local File Renamer`; executable `/opt/local-file-renamer/local-file-renamer`; launcher `/usr/share/applications/local-file-renamer.desktop` | `dpkg-query` Version is canonical. `/opt/local-file-renamer/app-version.json` is beside the executable. |
| Linux x64 portable | `Local_File_Renamer_vVERSION_Linux_x64/local-file-renamer` inside tar.gz | `app-version.json` is at that same top-level directory, beside the executable; `_internal/` holds the bundled runtime. No OS package registration. |

The Mac ZIP retains the branded, versioned top-level `.app` filename. Its executable is `Contents/MacOS/Local File Renamer VMAJOR_MINOR_PATCH`; metadata, not that name, is authoritative for new builds. The preserved Mac identifier contains spaces and is not a new reverse-DNS identifier; changing it would be a separate identity migration. Builds remain ad-hoc signed unless the maintainer supplies Developer ID/notarization credentials. Sweet Suite is neither installed nor modified by this project.

## Legacy Aliases

The verified public v1.12 Mac ZIP SHA-256 is `1b2aa6c5da75d3446916811ef0201ca405d195a5b0d2e6e9d48b6406874b63f2`. Its actual CFBundleIdentifier, CFBundleName, CFBundleDisplayName, executable, and app filename use `Local File Renamer V1_12`, while CFBundleShortVersionString is `0.0.0` and CFBundleVersion is absent. Treat that placeholder as unknown, not as an actual release version; its branded name identifies **1.12.0**.

Historical build specs for v1.0 through v1.12 used PyInstaller's default versioned bundle identity. Recognize names/IDs `Local File Renamer V1_0` through `Local File Renamer V1_12` and corresponding `.app` names as legacy aliases. Those older identities are supported by the historical specs; only the public v1.12 bundle's plist was inspected directly for this integration. The base name `Local File Renamer` also identifies the product. Do not trust `0.0.0` from an old Mac bundle as its real installed version. Preserve the detected install location when replacing a legacy versioned bundle.

Legacy Windows downloads (v1.6 onward) use `Local_File_Renamer_v1_N_Windows_x64.exe`; the internal executable name is `local-file-renamer.exe`. They are portable, not registry-registered installers, and may need filename-based legacy version detection. Legacy Linux DEBs keep `local-file-renamer` with versions such as `1.12`; these represent historical two-component versions, not a different app. Legacy tarballs have versioned `Local_File_Renamer_v1_N_Linux_x64` folders and lacked the new sidecar.

## Release Process

1. Set VERSION once. Build Mac with `build_mac_silicon.sh`; build Windows/Linux with `build_release.py` using the existing native CI. Mac plist, native Windows VersionInfo, actual binary architecture, Linux control metadata, sidecars, and packaged runtime checks must pass.
2. Final packages produce SHA256SUMS files and `Package_Metadata_macOS.json`, `Package_Metadata_Windows.json`, or `Package_Metadata_Linux.json`. Reports bind measured installed metadata to the exact final artifact hash. Optional notarization refreshes the Mac ZIP, checksum, and metadata report after stapling.
3. Create a new draft release; upload the Mac package, checksum and metadata report. Use the existing `publish-release.yml` workflow to upload Windows/Linux artifacts from a successful native build of the exact draft target commit. Do not replace previously published installer bytes.
4. Publish the release only after all intended formats are attached. `sweet-suite-manifest.yml` runs on publication or manual dispatch. It downloads public installer bytes, verifies their native-report hashes and GitHub digests, checks successful HTTPS downloads, validates schema/identity/versions and writes `docs/sweet-suite-release.json` atomically. It then commits the verified manifest and requests a Pages build.
5. Check the workflow and live manifest URL. On failure the prior manifest remains unchanged. The generator retains the latest verified record per OS/architecture/format/edition, so one platform can release independently; equal-version byte/URL changes and downgrades are refused.

Sweet Suite's manifest reader belongs in Sweet Suite's repository. No updater, background monitor, installer registration, or dependency on Sweet Suite was added to Local File Renamer.

## 1.13.0 Verification

- macOS arm64: built on Apple Silicon macOS 26.4; tested the built bundle and an independently extracted final ZIP. Both passed installed plist/sidecar/architecture verification and the complete packaged-app self-test. Code signature is ad-hoc, not Apple notarized; older macOS versions were not tested in this integration.
- Windows x64: built/tested on the Windows Server 2022 native GitHub runner. PowerShell VersionInfo verified ProductVersion/FileVersion `1.13.0`, ProductName `Local File Renamer`, OriginalFilename `local-file-renamer.exe`; actual PE machine type was x64. Packaged-app runtime tests passed. No installer registry was created or tested because this is a portable executable.
- Linux x64: built/tested on Ubuntu 22.04 (glibc 2.35). ELF machine type, adjacent sidecar, and DEB control metadata were verified. Mint 21.3 and Mint 22 containers each extracted and ran the final portable archive, installed and ran the DEB, and compared the installed dpkg Version with the DEB Version. UI checks used a virtual display, not a physical Mint desktop.
- All 95 unit tests passed. The release manifest workflow downloaded all four public installer files and compared computed SHA-256 values to the native metadata reports and GitHub asset digests before committing the manifest. Existing v1.12 installers were not replaced.
