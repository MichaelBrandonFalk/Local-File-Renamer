# Changelog

## 1.14.0 - 2026-12-17

- Load multiple copy destinations from desired_name, desired_name_2, desired_name_3, etc. in CSV or Excel plans; preview each destination separately and keep the original plan unchanged.
- Automatically enable copy mode for multi-destination sources and block in-place renaming before any originals change.
- Add opt-in shared season-art reuse with season lists/ranges, including multi-season episode deliveries and Series + Season sets.
- Group episode artwork under season parents with episode-only child names, for example s01/e01, while preserving NEB filenames and optional flat output.
- Preserve canonical package metadata and verified Sweet Suite release-manifest publication.

## 1.13.0 - 2026-12-08

- Use VERSION as the single canonical MAJOR.MINOR.PATCH source for app, package, and release metadata.
- Preserve the latest Mac bundle identity, fix its installed version fields, and add native Windows executable version resources.
- Keep the existing Linux DEB identity and ship app-version.json beside Mac and Linux executables.
- Generate Sweet Suite's release manifest only from public packages with matching native metadata verification reports and final SHA-256 checksums.
- Add release-time metadata, architecture, URL, checksum, and manifest validation without adding an updater or changing file-renaming behavior.
## 1.12 - 2026-11-16

- Start NEB Artwork folder browsing in Downloads when no folder is selected; honor existing selections and output-folder parents.
- Recognize source filenames with the art tag before the language, such as `_bg_eng_`, including nested episode artwork.
- Flag source aspect-ratio labels that conflict with the current NEB definitions for their art tag and dimensions; never silently relabel artwork.

## 1.11 - 2026-11-10

- Explicit shared-art reuse now applies to source art already labelled with an episode number, including Podcast Episodes.
- Recognize source episode ranges such as `s01_e01-e26` and `s01_e01-26` across all episode-based art types; the explicit Episode(s) selection controls output copies in reuse mode.
- Keep normal numbered-episode matching when reuse is off; preserve season/language filters and duplicate-source conflicts in reuse mode.
- Verify three episode-1 podcast assets produce all 54 required copies for episodes 1-18 without changing originals.

## 1.10 - 2026-11-10

- Preserve significant trailing spaces in source and output folder names, including folders selected with Browse.
- Preserve exact folder paths through CSV and Excel plan loading, export, and copy results.
- Mark whitespace-bearing Excel text as preserved for compatibility with spreadsheet editors.

## 1.9 - 2026-11-05

- Add opt-in shared artwork reuse for multiple selected episodes, accepting comma-separated numbers and ranges.
- Keep numbered episode art assigned to its original episode and retain source-conflict checks.
- Explain when unnumbered source art needs the shared-art option instead of reporting that Episode is required.

## 1.8 - 2026-11-05

- Accept artwork filenames without a language marker; use the Language selection, defaulting to English (`eng`).
- Recognize CarouselArt and TitleTreatment source tags and whitespace after an art tag.
- Keep explicit source languages as filters and retain duplicate-source conflict checks.
- Report preview failures separately from live-profile verification failures.

## 1.7 - 2026-10-27

- Added NEB Artwork to normalize existing titles or replace placeholders and build required-art copy plans without spreadsheet lookups.
- Link to NEB's live default profile and verify its current rules before preview and copy.
- Reuse Series artwork for distinct Series and Season deliveries with type-specific filenames and required variants.
- Detect multiple episodes in a source folder, filter episode ranges, and group outputs by type or episode.
- Report excluded extras, missing required artwork, and ambiguous sources; allow explicit source selection for conflicts.
- Keep original artwork unchanged and save a separate NEB results report.

## 1.6 - 2026-10-15

- Added a self-contained Windows x64 executable and Linux Mint x64 DEB and portable archive.
- Added native Windows and Linux builds with packaged-app runtime checks and Linux Mint compatibility checks.
- Added platform fonts, Windows and Linux app icons, and platform-appropriate file permission messages.
- Respect redirected Windows Downloads folders and localized Linux XDG Downloads folders.
- Reject reserved and invalid Windows file names before copying or renaming.
- Preserved the macOS Apple Silicon app and existing CSV, XLSX, and renamed-copy workflows.

## 1.5 - 2026-10-06

- Added optional Rename copies mode to keep source files in place.
- Default the copy destination to a new folder in Downloads, with an editable path and Browse control.
- Copy files under their desired names and report destination paths and per-file results.
- Keep the original rename plan intact in copy mode and save a separate results plan in the output folder.
- Protect source folders and skip existing output names unless overwrite is enabled.

## 1.4 - 2026-10-05

- Scan the selected folder before choosing where to save a CSV or spreadsheet.
- Report file access and subfolder permission errors instead of silently omitting files.
- Offer to include subfolders when no files are found directly in the selected folder.
- Prevent empty scans from creating or replacing a rename plan with a header-only export.

## 1.3 - 2026-07-13

- Replaced the app icon with the updated pomegranate tile artwork.
- Regenerated the full macOS `.icns` icon set.
- Updated the public download page icon asset.

## 1.2 - 2026-07-10

- Added a custom pomegranate tile app icon.
- Generated and applied a full macOS `.icns` icon set.
- Added the icon to the public download page.

## 1.1 - 2026-06-30

- Refreshed the desktop app with a soft purple and grey layout.
- Removed the single rename row workflow.
- Added CSV and `.xlsx` spreadsheet export options.
- Added plan browsing and loading for both CSV and `.xlsx` spreadsheets.
- Updated the public download page with the same visual direction.

## 1.0 - 2026-06-29

- Initial Apple Silicon macOS app.
- Added folder scanning to CSV.
- Added CSV loading and manual rename row input.
- Added confirmed local file rename execution.
- Added versioned PyInstaller build and zip packaging.
