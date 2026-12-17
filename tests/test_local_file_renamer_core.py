import csv
import errno
import os
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

from local_file_renamer_core import (
    EmptyScanError,
    RenameError,
    RenameRow,
    copy_rows,
    default_copy_output_folder,
    downloads_folder,
    load_rename_csv,
    load_rename_plan,
    rename_rows,
    scan_folder,
    write_scan_csv,
    write_scan_plan,
    write_copy_results,
    write_rename_plan,
    validate_file_name,
    requires_copy_mode,
)


class LocalFileRenamerCoreTests(unittest.TestCase):
    def test_multiple_destination_columns_in_csv_and_xlsx_make_twenty_five_copies(self):
        from local_file_renamer_core import _xlsx_sheet_xml
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            headers = ["folder_location", "current_name", "desired_name", *[f"desired_name_{n}" for n in range(2, 6)], "status"]
            data = []
            for number in range(1, 6):
                name = f"art_{number}_s01.jpg"
                (source / name).write_bytes(f"original-{number}".encode())
                data.append([str(source), name, *[f"art_{number}_s{season:02d}.jpg" for season in range(1, 6)], ""])
            for suffix in (".csv", ".xlsx"):
                with self.subTest(suffix=suffix):
                    plan = root / f"plan{suffix}"
                    if suffix == ".csv":
                        with plan.open("w", newline="", encoding="utf-8") as handle:
                            csv.writer(handle).writerows([headers, *data])
                    else:
                        write_rename_plan(str(plan), [])
                        with zipfile.ZipFile(plan) as archive:
                            parts = {name: archive.read(name) for name in archive.namelist()}
                        parts["xl/worksheets/sheet1.xml"] = _xlsx_sheet_xml([headers, *data]).encode()
                        with zipfile.ZipFile(plan, "w") as archive:
                            for name, content in parts.items():
                                archive.writestr(name, content)
                    before = plan.read_bytes()
                    rows = load_rename_plan(str(plan))
                    self.assertEqual(len(rows), 25)
                    self.assertTrue(requires_copy_mode(rows))
                    output = root / suffix[1:]
                    result = copy_rows(rows, str(output))
                    self.assertTrue(all(row.status.startswith("Copied:") for row in result))
                    self.assertEqual(len(list(output.iterdir())), 25)
                    for number in range(1, 6):
                        self.assertEqual((source / f"art_{number}_s01.jpg").read_bytes(), f"original-{number}".encode())
                        for season in range(1, 6):
                            self.assertEqual((output / f"art_{number}_s{season:02d}.jpg").read_bytes(), f"original-{number}".encode())
                    self.assertEqual(plan.read_bytes(), before)
                    results = write_copy_results(str(plan), str(output), result)
                    self.assertEqual(len(load_rename_plan(str(results))), 25)

    def test_numbered_only_columns_skip_blank_targets_and_sort_numerically(self):
        with tempfile.TemporaryDirectory() as temporary:
            plan = Path(temporary) / "plan.csv"
            with plan.open("w", newline="", encoding="utf-8") as handle:
                csv.writer(handle).writerows([
                    ["folder_location", "current_name", "desired_name_10", "desired_name_2", "desired_name_1"],
                    [temporary, "old.txt", "tenth.txt", "", "first.txt"],
                    [temporary, "blank.txt", "", "", ""],
                ])
            rows = load_rename_plan(str(plan))
            self.assertEqual([row.desired_name for row in rows], ["first.txt", "tenth.txt", ""])

    def test_duplicate_plan_headers_are_rejected_instead_of_losing_targets(self):
        with tempfile.TemporaryDirectory() as temporary:
            plan = Path(temporary) / "plan.csv"
            with plan.open("w", newline="", encoding="utf-8") as handle:
                csv.writer(handle).writerows([["folder_location", "current_name", "desired_name", "desired_name"], [temporary, "old.txt", "one.txt", "two.txt"]])
            with self.assertRaisesRegex(RenameError, "unique headers"):
                load_rename_plan(str(plan))

    def test_multi_target_in_place_rename_is_blocked_before_any_file_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "single.txt").write_bytes(b"single")
            (root / "shared.txt").write_bytes(b"shared")
            rows = [RenameRow(temporary, "single.txt", "changed.txt"), RenameRow(temporary, "shared.txt", "one.txt"), RenameRow(temporary, "shared.txt", "two.txt")]
            with self.assertRaisesRegex(RenameError, "Rename copies"):
                rename_rows(rows)
            self.assertEqual({path.name for path in root.iterdir()}, {"single.txt", "shared.txt"})

    def test_plan_formats_preserve_trailing_space_in_folder_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = str(Path(tmp) / "ReviveSchool ")
            expected = [RenameRow(folder, "old.jpg", "new.jpg")]
            for suffix in (".csv", ".xlsx"):
                with self.subTest(suffix=suffix):
                    plan = Path(tmp) / f"plan{suffix}"
                    write_rename_plan(str(plan), expected)
                    self.assertEqual(load_rename_plan(str(plan)), expected)
            with zipfile.ZipFile(Path(tmp) / "plan.xlsx") as archive:
                sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
                ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                text = sheet.find(".//s:c[@r='A2']/s:is/s:t", ns)
                self.assertEqual(text.get("{http://www.w3.org/XML/1998/namespace}space"), "preserve")

    def test_shared_string_paths_preserve_whitespace(self):
        from local_file_renamer_core import _xlsx_cell_value
        cell = ET.fromstring('<c xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" t="s"><v>0</v></c>')
        self.assertEqual(_xlsx_cell_value(cell, ["/example/ReviveSchool "]), "/example/ReviveSchool ")

    @unittest.skipIf(os.name == "nt", "Windows does not distinguish trailing-space directory names")
    def test_copy_and_rename_do_not_switch_to_trimmed_sibling_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exact, other, output = root / "ReviveSchool ", root / "ReviveSchool", root / "Copies "
            exact.mkdir()
            other.mkdir()
            (exact / "old.jpg").write_bytes(b"correct artwork")
            (other / "old.jpg").write_bytes(b"different artwork")
            for suffix in (".csv", ".xlsx"):
                plan = root / f"plan{suffix}"
                write_rename_plan(str(plan), [RenameRow(str(exact), "old.jpg", f"new{suffix}.jpg")])
                rows = load_rename_plan(str(plan))
                result = copy_rows(rows, str(output))
                self.assertTrue(result[0].status.startswith("Copied:"))
                self.assertEqual((output / f"new{suffix}.jpg").read_bytes(), b"correct artwork")
                self.assertEqual((other / "old.jpg").read_bytes(), b"different artwork")
            self.assertFalse((root / "Copies").exists())
            result = rename_rows([RenameRow(str(exact), "old.jpg", "renamed.jpg")])
            self.assertTrue(result[0].status.startswith("Renamed"))
            self.assertEqual((exact / "renamed.jpg").read_bytes(), b"correct artwork")
            self.assertTrue((other / "old.jpg").exists())

    def test_scan_folder_lists_files_without_subfolders_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_text("1", encoding="utf-8")
            (root / "nested").mkdir()
            (root / "nested" / "two.txt").write_text("2", encoding="utf-8")

            rows = scan_folder(str(root))

            self.assertEqual([row.current_name for row in rows], ["one.txt"])

    def test_scan_folder_can_include_subfolders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_text("1", encoding="utf-8")
            (root / "nested").mkdir()
            (root / "nested" / "two.txt").write_text("2", encoding="utf-8")

            rows = scan_folder(str(root), recursive=True)

            self.assertEqual([row.current_name for row in rows], ["two.txt", "one.txt"])

    def test_write_scan_csv_uses_required_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_text("1", encoding="utf-8")
            csv_path = root / "plan.csv"

            write_scan_csv(str(root), str(csv_path))

            with csv_path.open("r", newline="", encoding="utf-8") as handle:
                reader = csv.reader(handle)
                self.assertEqual(next(reader), ["folder_location", "current_name", "desired_name", "status"])

            rows = load_rename_csv(str(csv_path))
            self.assertEqual(rows[0].current_name, "one.txt")

    def test_write_scan_xlsx_round_trips_required_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_text("1", encoding="utf-8")
            xlsx_path = root / "plan.xlsx"

            write_scan_plan(str(root), str(xlsx_path))
            rows = load_rename_plan(str(xlsx_path))

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].folder_location, str(root))
            self.assertEqual(rows[0].current_name, "one.txt")
            self.assertEqual(rows[0].desired_name, "")

    def test_write_rename_xlsx_preserves_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xlsx_path = root / "plan.xlsx"
            rows = [RenameRow(str(root), "old.txt", "new.txt", "Ready")]

            write_rename_plan(str(xlsx_path), rows)
            loaded = load_rename_plan(str(xlsx_path))

            self.assertEqual(loaded[0].status, "Ready")

    def test_empty_scan_does_not_create_or_overwrite_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "empty"
            source.mkdir()
            for writer, extension in (
                (write_scan_csv, ".csv"),
                (write_scan_plan, ".csv"),
                (write_scan_plan, ".xlsx"),
            ):
                with self.subTest(writer=writer.__name__, extension=extension):
                    output = root / f"plan{extension}"
                    if output.exists():
                        output.unlink()
                    with self.assertRaises(EmptyScanError):
                        writer(str(source), str(output))
                    self.assertFalse(output.exists())
                    output.write_bytes(b"Existing plan")
                    with self.assertRaises(EmptyScanError):
                        writer(str(source), str(output))
                    self.assertEqual(output.read_bytes(), b"Existing plan")

    def test_subfolder_only_exports_populate_both_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            nested = source / "nested" / "deeper"
            nested.mkdir(parents=True)
            name = "Report, final 01.txt"
            (nested / name).write_text("data", encoding="utf-8")
            for extension in (".csv", ".xlsx"):
                with self.subTest(extension=extension):
                    output = root / f"plan{extension}"
                    write_scan_plan(str(source), str(output), recursive=True)
                    self.assertEqual(
                        load_rename_plan(str(output)),
                        [RenameRow(str(nested), name)],
                    )

    def test_scan_reports_unreadable_file_instead_of_skipping_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            entry = MagicMock()
            entry.path = str(Path(tmp) / "blocked.txt")
            entry.stat.side_effect = PermissionError(errno.EACCES, "Access denied")
            entries = MagicMock()
            entries.__enter__.return_value = iter([entry])
            with patch("local_file_renamer_core.os.scandir", return_value=entries):
                with self.assertRaisesRegex(RenameError, "Permission denied.*") as error:
                    scan_folder(tmp)
            self.assertIn("blocked.txt", str(error.exception))

    def test_recursive_scan_reports_unreadable_subfolder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "blocked"
            nested.mkdir()
            (root / "one.txt").write_text("data", encoding="utf-8")
            original_scandir = os.scandir

            def deny_subfolder(path):
                if Path(path) == nested:
                    raise PermissionError(errno.EPERM, "Access denied")
                return original_scandir(path)

            with patch("local_file_renamer_core.os.scandir", side_effect=deny_subfolder):
                with self.assertRaisesRegex(RenameError, "Permission denied"):
                    write_scan_plan(str(root), str(root / "plan.csv"), recursive=True)
            self.assertFalse((root / "plan.csv").exists())

    def test_recursive_scan_does_not_follow_directory_symlink_loops(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_text("data", encoding="utf-8")
            (root / "loop").symlink_to(root, target_is_directory=True)
            self.assertEqual(scan_folder(str(root), recursive=True), [RenameRow(str(root), "one.txt")])

    def test_rename_rows_renames_file_and_updates_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "old.txt").write_text("data", encoding="utf-8")
            rows = [RenameRow(str(root), "old.txt", "new.txt")]

            results = rename_rows(rows)

            self.assertFalse((root / "old.txt").exists())
            self.assertTrue((root / "new.txt").exists())
            self.assertEqual(results[0].current_name, "new.txt")
            self.assertEqual(results[0].desired_name, "")
            self.assertTrue(results[0].status.startswith("Renamed"))

    def test_rename_rows_does_not_overwrite_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "old.txt").write_text("old", encoding="utf-8")
            (root / "new.txt").write_text("new", encoding="utf-8")
            rows = [RenameRow(str(root), "old.txt", "new.txt")]

            results = rename_rows(rows)

            self.assertEqual((root / "old.txt").read_text(encoding="utf-8"), "old")
            self.assertEqual((root / "new.txt").read_text(encoding="utf-8"), "new")
            self.assertEqual(results[0].status, "Skipped: desired_name already exists")

    def test_copy_rows_creates_destination_and_preserves_originals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            original = source / "old.txt"
            original.write_bytes(b"original content")
            os.utime(original, (1000000000, 1000000000))
            output = root / "new" / "output"
            row = RenameRow(str(source), "old.txt", "new.txt")

            results = copy_rows([row], str(output))

            self.assertEqual(original.read_bytes(), b"original content")
            self.assertFalse((source / "new.txt").exists())
            self.assertEqual((output / "new.txt").read_bytes(), b"original content")
            self.assertEqual((output / "new.txt").stat().st_mtime, original.stat().st_mtime)
            self.assertEqual(results[0].folder_location, str(source))
            self.assertEqual(results[0].current_name, "old.txt")
            self.assertEqual(results[0].desired_name, "new.txt")
            self.assertTrue(results[0].status.startswith("Copied:"))
            self.assertIn(str(output.resolve() / "new.txt"), results[0].status)
            self.assertEqual(row.status, "")

    def test_copy_accepts_unchanged_name_in_different_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_bytes(b"data")
            output = root / "copies"
            result = copy_rows([RenameRow(str(root), "one.txt", "one.txt")], str(output))
            self.assertTrue(result[0].status.startswith("Copied:"))
            self.assertEqual((root / "one.txt").read_bytes(), (output / "one.txt").read_bytes())

    def test_copy_skips_blank_missing_and_invalid_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_text("data", encoding="utf-8")
            output = root / "copies"
            rows = [
                RenameRow(str(root), "one.txt"),
                RenameRow(str(root), "missing.txt", "missing-copy.txt"),
                RenameRow(str(root), "one.txt", "../outside.txt"),
            ]
            results = copy_rows(rows, str(output))
            self.assertEqual(results[0].status, "Skipped: desired_name is blank")
            self.assertEqual(results[1].status, "Not found")
            self.assertTrue(results[2].status.startswith("Error:"))
            self.assertEqual(list(output.iterdir()), [])
            self.assertFalse((root / "outside.txt").exists())

    def test_copy_does_not_create_output_for_blank_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "copies"
            copy_rows([RenameRow(tmp, "one.txt")], str(output))
            self.assertFalse(output.exists())

    def test_copy_skips_existing_destinations_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_bytes(b"original")
            output = root / "copies"
            output.mkdir()
            (output / "new.txt").write_bytes(b"existing")
            results = copy_rows([RenameRow(tmp, "one.txt", "new.txt")], str(output))
            self.assertTrue(results[0].status.startswith("Skipped:"))
            self.assertEqual((output / "new.txt").read_bytes(), b"existing")
            self.assertEqual((root / "one.txt").read_bytes(), b"original")

    def test_copy_overwrites_only_destination_when_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_bytes(b"original")
            output = root / "copies"
            output.mkdir()
            (output / "new.txt").write_bytes(b"existing")
            results = copy_rows([RenameRow(tmp, "one.txt", "new.txt")], str(output), allow_overwrite=True)
            self.assertTrue(results[0].status.startswith("Copied:"))
            self.assertEqual((output / "new.txt").read_bytes(), b"original")
            self.assertEqual((root / "one.txt").read_bytes(), b"original")

    def test_failed_overwrite_preserves_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_bytes(b"original")
            output = root / "copies"
            output.mkdir()
            target = output / "new.txt"
            target.write_bytes(b"existing")
            with patch("local_file_renamer_core.shutil.copy2", side_effect=OSError("Disk full")):
                results = copy_rows([RenameRow(tmp, "one.txt", "new.txt")], str(output), allow_overwrite=True)
            self.assertIn("Disk full", results[0].status)
            self.assertEqual(target.read_bytes(), b"existing")
            self.assertEqual(list(output.iterdir()), [target])

    def test_failed_copy_removes_partial_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_bytes(b"original")
            output = root / "copies"
            with patch("local_file_renamer_core.shutil.copyfileobj", side_effect=OSError("Disk full")):
                results = copy_rows([RenameRow(tmp, "one.txt", "new.txt")], str(output))
            self.assertIn("Disk full", results[0].status)
            self.assertFalse((output / "new.txt").exists())
            self.assertEqual((root / "one.txt").read_bytes(), b"original")

    def test_copy_rejects_source_folder_and_symlink_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            (source / "one.txt").write_bytes(b"original")
            alias = root / "alias"
            alias.symlink_to(source, target_is_directory=True)
            for output in (source, alias):
                with self.subTest(output=output):
                    with self.assertRaisesRegex(RenameError, "different from the source"):
                        copy_rows([RenameRow(str(source), "one.txt", "new.txt")], str(output), True)
                    self.assertFalse((source / "new.txt").exists())

    def test_copy_overwrite_replaces_link_without_changing_other_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "one.txt"
            other = root / "other.txt"
            original.write_bytes(b"original")
            other.write_bytes(b"other original")
            output = root / "copies"
            output.mkdir()
            (output / "new.txt").symlink_to(other)
            results = copy_rows([RenameRow(tmp, "one.txt", "new.txt")], str(output), True)
            self.assertTrue(results[0].status.startswith("Copied:"))
            self.assertEqual(other.read_bytes(), b"other original")
            self.assertEqual((output / "new.txt").read_bytes(), b"original")
            self.assertFalse((output / "new.txt").is_symlink())

    def test_duplicate_copy_names_do_not_silently_replace_previous_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("one", "two"):
                (root / name).mkdir()
                (root / name / "old.txt").write_text(name, encoding="utf-8")
            rows = [RenameRow(str(root / name), "old.txt", "same.txt") for name in ("one", "two")]
            output = root / "copies"
            results = copy_rows(rows, str(output))
            self.assertTrue(results[0].status.startswith("Copied:"))
            self.assertTrue(results[1].status.startswith("Skipped:"))
            self.assertEqual((output / "same.txt").read_text(encoding="utf-8"), "one")

    def test_default_copy_folder_is_new_and_inside_downloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with patch("local_file_renamer_core.downloads_folder", return_value=home / "Downloads"):
                folder = default_copy_output_folder()
                self.assertEqual(folder.parent, home / "Downloads")
                self.assertFalse(folder.exists())
                folder.mkdir(parents=True)
                next_folder = default_copy_output_folder()
                self.assertNotEqual(folder, next_folder)
                self.assertFalse(next_folder.exists())

    def test_copy_results_preserve_input_and_existing_outputs_in_both_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "copies"
            output.mkdir()
            rows = [RenameRow(tmp, "old.txt", "new.txt", "Copied: old.txt -> new.txt")]
            for extension in (".csv", ".xlsx"):
                with self.subTest(extension=extension):
                    plan = root / f"plan{extension}"
                    write_rename_plan(str(plan), [RenameRow(tmp, "old.txt", "new.txt")])
                    original_plan = plan.read_bytes()
                    occupied = output / f"plan_results{extension}"
                    occupied.write_bytes(b"Do not overwrite this copy")
                    result_path = write_copy_results(str(plan), str(output), rows)
                    self.assertNotEqual(result_path, occupied)
                    self.assertEqual(occupied.read_bytes(), b"Do not overwrite this copy")
                    self.assertEqual(plan.read_bytes(), original_plan)
                    self.assertEqual(load_rename_plan(str(result_path)), rows)

    def test_windows_names_cannot_escape_folder_or_use_devices(self):
        with patch("local_file_renamer_core.sys.platform", "win32"):
            for name in ("nested\\file.txt", "C:other.txt", "CON", "con.txt", "NUL.csv", "LPT1.txt", "file.", 'bad"name', "file:stream", "bad?.txt", "bad\x01.txt"):
                with self.subTest(name=name):
                    with self.assertRaises(RenameError):
                        validate_file_name(name, "desired_name")
            self.assertEqual(validate_file_name("Report 2026.txt", "desired_name"), "Report 2026.txt")

    def test_linux_downloads_uses_configured_directory_without_running_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            config.mkdir()
            (config / "user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Local Downloads"\n', encoding="utf-8")
            with patch("local_file_renamer_core.sys.platform", "linux"), patch(
                "local_file_renamer_core.Path.home", return_value=root
            ), patch.dict(os.environ, {"XDG_CONFIG_HOME": str(config)}):
                self.assertEqual(downloads_folder(), root / "Local Downloads")
                (config / "user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$(touch SHOULD_NOT_RUN)"\n', encoding="utf-8")
                self.assertEqual(downloads_folder(), root / "Downloads")

    def test_windows_downloads_uses_known_folder_and_frees_result(self):
        import ctypes

        with tempfile.TemporaryDirectory() as tmp:
            expected = Path(tmp) / "Redirected Downloads"
            windows = MagicMock()

            def lookup(identifier, flags, token, directory):
                directory._obj.value = str(expected)
                return 0

            windows.shell32.SHGetKnownFolderPath.side_effect = lookup
            with patch("local_file_renamer_core.sys.platform", "win32"), patch.object(
                ctypes, "windll", windows, create=True
            ):
                self.assertEqual(downloads_folder(), expected)
            windows.ole32.CoTaskMemFree.assert_called_once()


if __name__ == "__main__":
    unittest.main()
