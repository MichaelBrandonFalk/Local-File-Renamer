# Local File Renamer

Sweet Suite integration: the public [release manifest](https://michaelbrandonfalk.github.io/Local-File-Renamer/sweet-suite-release.json) contains verified per-platform versions, direct download URLs, and final-file SHA-256 checksums. See [SWEET_SUITE.md](SWEET_SUITE.md) for installed identities, portable layouts, legacy aliases, and release verification. Local File Renamer does not install Sweet Suite or run its own updater.

Local File Renamer is a desktop app for Windows, Linux Mint, and macOS. Build a CSV or spreadsheet rename plan from a local folder, then rename the files in place or save renamed copies in a separate folder.

## Download

Download the current builds from the public releases page. The Mac build is 1.13.1, and Windows and Linux are 1.13.0.

- [Windows x64 executable](https://github.com/MichaelBrandonFalk/Local-File-Renamer/releases/download/v1.14.0/Local_File_Renamer_v1_14_0_Windows_x64.exe)
- [Linux Mint amd64 installer](https://github.com/MichaelBrandonFalk/Local-File-Renamer/releases/download/v1.14.0/Local_File_Renamer_v1_14_0_Linux_Mint_amd64.deb)
- [Linux x64 portable archive](https://github.com/MichaelBrandonFalk/Local-File-Renamer/releases/download/v1.14.0/Local_File_Renamer_v1_14_0_Linux_x64.tar.gz)
- [macOS Apple Silicon ZIP](https://github.com/MichaelBrandonFalk/Local-File-Renamer/releases/download/v1.14.0/Local_File_Renamer_v1_14_0_macOS_Apple_Silicon.zip)

## Compatibility

The downloads bundle Python and Tcl/Tk. Users do not need Python, pip, Homebrew, PyInstaller, or development tools installed.

| Download | Supported System | Opening the App |
| --- | --- | --- |
| Windows `.exe` | Windows 10/11, x64 | Open the downloaded executable. No installer or administrator access needed. |
| Mint `.deb` | Linux Mint 21.x/22.x, amd64 | Open in Mint's package installer, install, then launch Local File Renamer from the application menu. |
| Linux `.tar.gz` | Mint 21.x/22.x and compatible desktop Linux with glibc 2.35+, x64 | Extract the full archive and open `local-file-renamer` inside it. Keep `_internal` beside the executable. |
| macOS `.zip` | macOS 11 Big Sur or newer, Apple Silicon | Extract the ZIP and open the `.app`. |

The Mint installer declares the standard desktop library dependencies and includes an application-menu launcher and icon. Windows and Linux ARM builds are not included. The macOS public build remains ad-hoc signed; Developer ID signing and notarization require an Apple developer certificate.

## What It Does

- Links to the current NEB Standard profile to normalize artwork titles and copy only the required art for a selected type.
- Scans a selected local folder.
- Offers to scan subfolders when the selected folder has no files directly inside it.
- Reports permission errors and prevents empty scans from saving a blank export.
- Writes a CSV or `.xlsx` spreadsheet with `folder_location`, `current_name`, `desired_name`, and `status`.
- Lets you browse to and load an edited CSV or spreadsheet rename plan.
- Renames actual files after you click `Run Renames` and confirm.
- Optionally copies files under their desired names to a separate output folder, leaving originals in place.
- Writes status results back to the loaded plan for in-place renames, or to a separate output report in copy mode.
- Uses a custom pomegranate tile app icon.

## CSV Format

```csv
folder_location,current_name,desired_name,status
/Users/me/Desktop/files,old-name.txt,new-name.txt,
```

The `.xlsx` spreadsheet uses the same columns. `desired_name` must be a file name only, not a path. Existing files are not overwritten unless you enable the overwrite option in the app.

Exports populate `folder_location` and `current_name` for each file found. The `desired_name` and `status` columns start blank. Enable `Include subfolders` to list files inside nested folders. If macOS blocks access, choose the folder with `Browse` and grant the app access in System Settings > Privacy & Security > Files and Folders.

Folder names can contain significant trailing spaces on macOS and Linux. Use `Browse` to select the exact folder; the app preserves its full path, including whitespace, in scans, NEB previews, CSV/Excel plans, and copy destinations. It does not silently substitute another folder with a trimmed name.

## NEB Artwork

### Multiple Copies and Seasons

Manual CSV and Excel plans can add `desired_name_2`, `desired_name_3`, and further numbered destination columns alongside `desired_name`. Numbered-only headers starting with `desired_name_1` are also supported. Every nonblank destination becomes a separate preview row and copy; blank destination cells are skipped. Headers must be unique. A plan with multiple destinations for the same original automatically enables `Rename copies` and cannot run in rename-in-place mode. Copy results use one ordinary result row per output, and the original wide plan remains unchanged.

In NEB Artwork, enable `Reuse shared artwork for selected seasons` and enter a season list (`1,3,5`) or range (`1-5` or `s01-s05`) to reuse a season's artwork for those seasons. Duplicate matching sources still need explicit selection. With reuse off, a season range filters each source to its own season and reports missing selections. Season and episode reuse can be combined when deliberately sharing images across both axes.

With grouping enabled, standard episode delivery folders are now `s01/e01`, `s01/e02`, `s02/e01`, etc.; yearly episode types use a year parent such as `s2026/e01`. Actual filenames still contain the season and episode according to NEB. Standalone season-art deliveries use `s01`, `s02`, etc. Combined Series + Season retains its existing `Series` and `Season NN` folders. Turn grouping off for flat output.

Open `NEB Artwork` to build a delivery set directly from downloaded artwork, without spreadsheet replacements or lookups.

Browse starts in Downloads when no folder is selected. Existing folder selections are honored; an output folder that does not yet exist opens its existing parent. Enable `Include subfolders` to scan artwork grouped into resolution folders. Both source orders (`_eng_bg_` and `_bg_eng_`) are recognized; output names always follow the current NEB recipe. Incorrect aspect-ratio labels are flagged, not silently repaired. Standard Episode deliveries and Podcast Episodes have different required variants; consult the live profile for the selected type.

1. Choose the source folder and artwork type. The type choices and required variants come from NEB's current default profile.
2. Enter a `Title override` to replace placeholders or correct a title. Leave it blank to normalize the title already in each filename.
3. For `Series + Season`, select the season. The same source files are copied into separate `Series` and `Season NN` folders under the output, with their respective NEB filenames and required art sets. Originals are unchanged.
4. For Episode, season and episode are detected from filenames; `S1` / `Season 1` folders can supply the season. Optional episode lists or ranges filter the set, for example `1-12, 15`. Each episode can have its own output folder. Missing selected episodes are reported.
5. Build the preview, review required matches, missing art, and excluded extras, then click `Copy & Rename`. When several sources match the same required output, select the intended source and click `Use Selected Match`. No version is chosen automatically.

`Required art only` defaults to enabled. Turning it off normalizes the artwork sizes allowed for the selected type. `Group by type / season / episode` controls output subfolders. Copies default to a fresh folder in Downloads, with an editable output path. A separate `neb_artwork_results.csv` records copied paths, missing requirements, conflicts, and exclusions.

To reuse the same artwork across multiple episodes, enable `Reuse shared artwork for selected episodes` and enter a list such as `1,2,3` or a range such as `1-18`. Each selected episode receives its own correctly named copies, even if the source files already contain an episode label such as `e01` or `e01-e26`. This applies to Episode, Podcast Episodes, and other episode-based art types. With reuse enabled, the Episode(s) input controls output episodes; the source episode/range label is treated as a template label. Language filters still apply; source season filtering remains unless season reuse is explicitly enabled. Multiple matching sources remain conflicts requiring explicit selection. With reuse off (the default), numbered source files remain assigned to their own episode; range-labelled sources prompt you to enable reuse rather than guessing.

NEB Standard is refreshed from [NEB's generated default-profile feed](https://michaelbrandonfalk.github.io/NameEverythingBetter/default-profile.json) before building a preview and again before copying. If the default rules changed after preview, copying is blocked until a new preview is built. A network or unsupported-profile error stops the NEB operation; it does not silently use old rules. Cached/bundled definitions only provide initial form choices. Normal spreadsheet-based renaming remains available offline.

The feed is generated by NEB's own engine on every site deployment. It includes the default title rules, language codes, art types, templates, and required variants, plus engine-generated examples that this app validates. Future schema or unsupported normalization changes require an app update rather than generating incorrect names. Only public profile data is downloaded; artwork, titles, and local paths are never uploaded.

Matching uses the art tag, aspect ratio, dimensions, extension, language, and episode metadata in filenames. The tool copies bytes; it does not inspect actual pixel dimensions, resize images, convert formats, or manufacture missing artwork.

Source filenames do not need a language marker. Choose `Language` in the NEB Artwork dialog; it defaults to English (`eng`). Explicit language markers in source names still filter matches. Source tags may use `BG`, `CA`, `CarouselArt`, or `TitleTreatment`; output names always follow the live NEB profile.

## Rename Copies

Select `Rename copies` after loading an edited plan. The output defaults to a new `Renamed Files` folder in Downloads. Edit `Output folder` or use `Browse` to choose a different destination, then click `Copy & Rename` and confirm. The folder is created when the run starts.

Windows uses the system Downloads location, including redirected folders. Linux uses the configured XDG Downloads folder, including localized names. The displayed output path remains selected between runs; choose a different empty folder for a fresh set of copies.

Rows with a blank `desired_name` are skipped. Copies from all source folders go directly into the selected output folder. Duplicate output names are skipped unless `Allow overwrite existing files` is enabled. An output folder cannot also be a source folder.

The original files and input plan stay in place. A separate results plan is saved in the output folder, in the same CSV or XLSX format as the input. Copy results retain the source names and desired names, with the destination recorded in `status`. Existing copies and reports are not replaced unless file overwrite is explicitly enabled; reports always receive a unique name.

## Build Locally

Builders require Python 3.13 or newer with Tkinter. On Windows or Linux:

```bash
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python build_release.py
```

On Linux, build on Ubuntu 22.04 or Linux Mint 21 for the oldest supported glibc baseline. A graphical session is required for package checks; CI uses `xvfb-run -a python build_release.py`. The Linux builder also requires `dpkg-deb`.

On an Apple Silicon Mac:

```bash
python3 -m unittest discover -s tests
./build_mac_silicon.sh
```

Builds place versioned release packages and SHA-256 checksums in `downloads/`. Windows and Linux builds run the packaged application through CSV/XLSX export, plan loading, copying, results reporting, renaming, and window-layout checks before packaging completes.

GitHub Actions builds on native Windows and Linux runners, then verifies both the portable archive and installed DEB in Linux Mint 21.3 and 22 containers. Containers verify the application and its desktop libraries with a virtual display; they do not simulate the full Cinnamon, MATE, or Xfce desktop.

## Notarized Public Release

For a public build that opens normally on downloaded Macs, sign and notarize with an Apple Developer ID certificate:

```bash
export CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"
export NOTARY_PROFILE="your-notarytool-profile"
./notarize_mac_release.sh
```

## Versioning

Each update should increment `VERSION`, add a `CHANGELOG.md` entry, build a new versioned app name, and publish a new GitHub release.
