from __future__ import annotations

import json
import platform
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest.mock import patch

from local_file_renamer_core import APP_VERSION, RenameRow, load_rename_plan, write_rename_plan


def run_checks(report_path: Path) -> None:
    from local_file_renamer_app import LocalFileRenamerApp

    report = {"version": APP_VERSION, "platform": platform.platform(), "checks": []}
    app = None
    try:
        if getattr(sys, "frozen", False):
            from release_metadata import binary_arch, verify_mac, verify_sidecar, verify_windows
            executable = Path(sys.executable)
            if platform.system() == "Darwin":
                report["installedMetadata"] = verify_mac(executable.parent.parent.parent)
            elif platform.system() == "Windows":
                report["installedMetadata"] = verify_windows(executable)
            else:
                report["installedMetadata"] = verify_sidecar(executable.parent)
                assert binary_arch(executable, "linux") == "x64"
            report["checks"].append("installed-version-metadata")
        app = LocalFileRenamerApp()
        app.update_idletasks()
        for size in ("1020x620", "1120x720"):
            app.geometry(size)
            app.copy_mode_var.set(True)
            app.update_output_controls()
            app.update_idletasks()
            assert app.output_controls.winfo_ismapped()
            assert app.run_button.cget("text") == "Copy & Rename"
            left, top = app.winfo_rootx(), app.winfo_rooty()
            width, height = app.winfo_width(), app.winfo_height()
            pending = list(app.winfo_children())
            while pending:
                widget = pending.pop()
                pending.extend(widget.winfo_children())
                if widget.winfo_ismapped():
                    x, y = widget.winfo_rootx() - left, widget.winfo_rooty() - top
                    assert x >= 0 and y >= 0 and x + widget.winfo_width() <= width + 1 and y + widget.winfo_height() <= height + 1, str(widget)
            report["checks"].append(f"layout-{size}")
        if platform.system() != "Darwin":
            assert hasattr(app, "app_icon")
            report["checks"].append("bundled-icon")

        with tempfile.TemporaryDirectory(prefix="local-file-renamer-check-") as temporary:
            root = Path(temporary)
            folder_suffix = "" if platform.system() == "Windows" else " "
            source = root / f"source{folder_suffix}"
            source.mkdir()
            content = b"Local File Renamer portable package verification\n"
            (source / "original.txt").write_bytes(content)
            app.folder_var.set(str(source))
            app.recursive_var.set(False)
            for suffix in (".csv", ".xlsx"):
                plan = root / f"plan{suffix}"
                with patch("local_file_renamer_app.filedialog.asksaveasfilename", return_value=str(plan)), patch(
                    "local_file_renamer_app.messagebox.askyesno", return_value=False
                ), patch(
                    "local_file_renamer_app.messagebox.showerror"
                ) as error:
                    app.export_scan(suffix)
                assert not error.called, error.call_args
                assert load_rename_plan(str(plan)) == [RenameRow(str(source), "original.txt")]
                write_rename_plan(str(plan), [RenameRow(str(source), "original.txt", "renamed.txt")])
                app.plan_var.set(str(plan))
                with patch("local_file_renamer_app.messagebox.showerror") as error:
                    app.load_plan()
                assert not error.called, error.call_args
                output = root / f"copies-{suffix[1:]}{folder_suffix}"
                app.output_folder_var.set(str(output))
                app.copy_mode_var.set(True)
                with patch("local_file_renamer_app.messagebox.askyesno", return_value=True), patch(
                    "local_file_renamer_app.messagebox.showerror"
                ) as error:
                    app.run_renames()
                assert not error.called, error.call_args
                assert (output / "renamed.txt").read_bytes() == content
                assert (source / "original.txt").read_bytes() == content
                assert app.rows[0].status.startswith("Copied:")
                assert load_rename_plan(str(plan))[0].desired_name == "renamed.txt"
                assert load_rename_plan(str(output / f"plan_results{suffix}"))[0].status.startswith("Copied:")
                report["checks"].append(f"export-load-copy-results-{suffix[1:]}")
            if folder_suffix:
                assert not (root / "source").exists()
                assert not (root / "copies-csv").exists()
                assert not (root / "copies-xlsx").exists()
                report["checks"].append("significant-folder-whitespace")
            app.copy_mode_var.set(False)
            app.update_output_controls()
            with patch("local_file_renamer_app.messagebox.askyesno", return_value=True), patch(
                "local_file_renamer_app.messagebox.showerror"
            ) as error:
                app.run_renames()
            assert not error.called, error.call_args
            assert (source / "renamed.txt").read_bytes() == content
            assert not (source / "original.txt").exists()
            report["checks"].append("rename-in-place")
            from neb_artwork import build_artwork_plan, read_profile
            from neb_artwork_ui import NEBArtworkDialog
            import certifi
            import ssl

            ssl.create_default_context(cafile=certifi.where())
            profile = read_profile()
            dialog = NEBArtworkDialog(app, profile=profile, auto_refresh=False)
            assert not dialog.reuse_shared_art.get()
            assert not dialog.reuse_shared_seasons.get()
            dialog.geometry("760x600")
            for type_name in (*profile.types, "Series + Season"):
                dialog.selected_type.set(type_name)
                dialog.show_fields()
                dialog.update_idletasks()
                pending = list(dialog.winfo_children())
                left, top = dialog.winfo_rootx(), dialog.winfo_rooty()
                while pending:
                    widget = pending.pop()
                    pending.extend(widget.winfo_children())
                    if widget.winfo_ismapped():
                        x, y = widget.winfo_rootx() - left, widget.winfo_rooty() - top
                        assert x >= 0 and y >= 0 and x + widget.winfo_width() <= dialog.winfo_width() + 1 and y + widget.winfo_height() <= dialog.winfo_height() + 1, str(widget)
            downloads_fixture = root / "Downloads"
            downloads_fixture.mkdir()
            dialog.folder.set("")
            with patch("neb_artwork_ui.downloads_folder", return_value=downloads_fixture), patch("neb_artwork_ui.filedialog.askdirectory", return_value="") as browse:
                dialog.browse(dialog.folder)
            assert browse.call_args.kwargs["initialdir"] == str(downloads_fixture)
            report["checks"].append("neb-browse-defaults-to-downloads")
            dialog.destroy()
            art = root / f"art{folder_suffix}"
            art.mkdir()
            for episode in (1, 2):
                for dimensions in ("3840x2160", "1920x1080", "2560x1440"):
                    (art / f"TITLE_s01_e{episode:02d}_eng_bg_16x9_{dimensions}.jpg").write_bytes(content)
            plan = build_artwork_plan(str(art), profile, "Episode", {"title": "When Hope Calls", "language": "English"})
            destination = root / "neb-copies"
            app.accept_neb_plan(plan, str(destination))
            with patch("local_file_renamer_app.fetch_current_profile", return_value=profile), patch(
                "local_file_renamer_app.messagebox.askyesno", return_value=True
            ), patch("local_file_renamer_app.messagebox.showerror") as error:
                app.run_renames()
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline and not (destination / "neb_artwork_results.csv").exists():
                    app.update()
                    time.sleep(0.01)
            assert not error.called, error.call_args
            assert len(list(destination.rglob("*.jpg"))) == 4
            assert len(list(art.glob("*.jpg"))) == 6
            assert (destination / "neb_artwork_results.csv").is_file()
            report["checks"].extend(["neb-profile-conformance", "neb-dialog-all-art-types", "bundled-tls-certificates", "neb-two-episodes-required-only-copy-and-report"])
            from neb_artwork import copy_artwork_plan
            shared = root / "shared-art"
            shared.mkdir()
            for dimensions in ("3840x2160", "1920x1080"):
                (shared / f"Show_BG_16x9_{dimensions}.jpg").write_bytes(content)
            shared_plan = build_artwork_plan(str(shared), profile, "Episode", {"title": "Show", "season": "1", "episode": "1-12", "language": "English"}, reuse_shared_art=True)
            shared_output = root / "shared-copies"
            copy_artwork_plan(shared_plan, shared_plan.rows, str(shared_output))
            assert len(list(shared_output.rglob("*.jpg"))) == 24
            assert len(list(shared.glob("*.jpg"))) == 2
            assert all(path.read_bytes() == content for path in shared_output.rglob("*.jpg"))
            report["checks"].append("neb-shared-art-twelve-episode-copy")
            podcast = root / "podcast-template"
            podcast.mkdir()
            values = {"title": "Example Podcast", "season": "1", "language": "English"}
            for variant in profile.types["Podcast Episodes"]["variants"]:
                filename = profile.filename("Podcast Episodes", {**values, "episode": "1"}, variant)
                (podcast / filename).write_bytes(content)
            podcast_plan = build_artwork_plan(str(podcast), profile, "Podcast Episodes", {**values, "episode": "1-18"}, reuse_shared_art=True)
            podcast_output = root / "podcast-copies"
            copy_artwork_plan(podcast_plan, podcast_plan.rows, str(podcast_output))
            assert len(list(podcast_output.rglob("*.jpg"))) == 54
            assert len(list(podcast.glob("*.jpg"))) == 3
            assert all(path.read_bytes() == content for path in podcast_output.rglob("*.jpg"))
            report["checks"].append("neb-numbered-podcast-art-eighteen-episode-reuse")
            ranged = root / "range-template"
            ranged.mkdir()
            for dimensions in ("3840x2160", "1920x1080"):
                (ranged / f"Show_s01_e01-e26_eng_bg_16x9_{dimensions}.jpg").write_bytes(content)
            range_plan = build_artwork_plan(str(ranged), profile, "Episode", {"language": "English", "episode": "1-26"}, reuse_shared_art=True)
            range_output = root / "range-copies"
            copy_artwork_plan(range_plan, range_plan.rows, str(range_output))
            assert len(list(range_output.rglob("*.jpg"))) == 52
            assert len(list(ranged.glob("*.jpg"))) == 2
            assert all(path.read_bytes() == content for path in range_output.rglob("*.jpg"))
            report["checks"].append("neb-range-labelled-episode-art-twenty-six-episode-reuse")
            nested = root / "nested-art"
            for dimensions, ratio in (("1920x1080", "16x9"), ("3840x2160", "16x9"), ("3000x3000", "1x1")):
                directory = nested / dimensions
                directory.mkdir(parents=True)
                for episode in range(1, 26):
                    source_ratio = "11x1" if ratio == "1x1" and episode > 1 else ratio
                    (directory / f"Show_s01_e{episode:02d}_bg_eng_{source_ratio}_{dimensions}.jpg").write_bytes(content)
            nested_plan = build_artwork_plan(str(nested), profile, "Episode", {"title": "Show", "season": "1", "episode": "1-25", "language": "English"})
            assert all(len(item.rows) == 1 for item in nested_plan.requirements)
            assert sum("aspect ratio 11x1" in row.status for row in nested_plan.rows) == 24
            nested_output = root / "nested-copies"
            copy_artwork_plan(nested_plan, nested_plan.rows, str(nested_output))
            assert len(list(nested_output.rglob("*.jpg"))) == 50
            assert len(list(nested.rglob("*.jpg"))) == 75
            assert all(path.read_bytes() == content for path in nested_output.rglob("*.jpg"))
            report["checks"].append("neb-nested-resolution-folders-reversed-tokens-and-ratio-warnings")
            assert (destination / "s01" / "e01").is_dir()
            assert not (destination / "s01_e01").exists()
            seasonal = root / "season-source"
            seasonal.mkdir()
            for variant in profile.types["Season Placeholder"]["variants"]:
                filename = profile.filename("Season Placeholder", {"title": "Show", "season": "1", "language": "English"}, variant)
                (seasonal / filename).write_bytes(content)
            seasons_plan = build_artwork_plan(str(seasonal), profile, "Season Placeholder", {"title": "Show", "season": "1-5", "language": "English"}, reuse_shared_seasons=True)
            seasons_output = root / "season-copies"
            copy_artwork_plan(seasons_plan, seasons_plan.rows, str(seasons_output))
            expected = len(profile.types["Season Placeholder"]["variants"])
            for season in range(1, 6):
                assert len(list((seasons_output / f"s{season:02d}").glob("*"))) == expected
            assert len(list(seasonal.iterdir())) == expected
            report["checks"].extend(["neb-shared-season-art-five-seasons", "neb-season-parent-episode-child-folders"])
            multi_plan = root / "multiple-destinations.csv"
            import csv
            with multi_plan.open("w", newline="", encoding="utf-8") as handle:
                csv.writer(handle).writerows([["folder_location", "current_name", "desired_name", "desired_name_2"], [str(seasonal), next(seasonal.iterdir()).name, "first.jpg", "second.jpg"]])
            app.plan_var.set(str(multi_plan))
            app.copy_mode_var.set(False)
            app.load_plan()
            assert app.copy_mode_var.get()
            assert len(app.rows) == 2
            from local_file_renamer_core import copy_rows
            results = copy_rows(app.rows, str(root / "multi-copies"))
            assert all(row.status.startswith("Copied:") for row in results)
            report["checks"].append("multi-destination-plan-load-and-copy")
        report["success"] = True
    except Exception:
        report["success"] = False
        report["error"] = traceback.format_exc()
        raise
    finally:
        if app is not None:
            app.destroy()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
