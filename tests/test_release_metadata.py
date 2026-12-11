import copy
import json
import plistlib
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from generate_sweet_suite_release import PREFIX, check_installed_metadata, generate, merge_records, validate_manifest
from local_file_renamer_core import APP_VERSION
from release_metadata import APP_ID, APP_NAME, MAC_BUNDLE_ID, VERSION, binary_arch, read_version, verify_mac, verify_sidecar, write_sidecar, write_windows_resource


class ReleaseMetadataTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def record(self, version=VERSION, system="windows", format_name="exe"):
        suffix = "Windows_x64.exe" if system == "windows" else "Linux_Mint_amd64.deb"
        return {"version": version, "os": system, "arch": "x64", "format": format_name,
                "url": f"{PREFIX}v{version}/Local_File_Renamer_v{version.replace('.', '_')}_{suffix}", "sha256": "a" * 64}

    def test_one_canonical_semver_source(self):
        self.assertEqual(APP_VERSION, VERSION)
        self.assertEqual(VERSION, Path(__file__).resolve().parents[1].joinpath("VERSION").read_text().strip())
        path = self.root / "VERSION"
        for invalid in ("0.0.0", "1.12", "v1.13.0", "01.13.0", "1.13.0-beta", "65536.0.0"):
            with self.subTest(version=invalid):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    read_version(path)

    def test_sidecar_preserves_identity_and_rejects_placeholder(self):
        write_sidecar(self.root)
        self.assertEqual(verify_sidecar(self.root), {"appId": APP_ID, "name": APP_NAME, "version": VERSION})
        (self.root / "app-version.json").write_text(json.dumps({"appId": APP_ID, "name": APP_NAME, "version": "0.0.0"}))
        with self.assertRaises(ValueError):
            verify_sidecar(self.root)

    def test_mac_bundle_keeps_existing_id_and_real_versions(self):
        bundle = self.root / "App.app"
        binary_dir = bundle / "Contents" / "MacOS"
        binary_dir.mkdir(parents=True)
        binary = binary_dir / "test"
        binary.write_bytes(struct.pack("<II", 0xFEEDFACF, 0x0100000C) + b"\0" * 56)
        write_sidecar(bundle / "Contents" / "Resources")
        info = {"CFBundleIdentifier": MAC_BUNDLE_ID, "CFBundleShortVersionString": VERSION,
                "CFBundleVersion": VERSION, "CFBundleExecutable": "test", "CFBundleDisplayName": APP_NAME}
        plist = bundle / "Contents" / "Info.plist"
        plist.write_bytes(plistlib.dumps(info))
        self.assertEqual(verify_mac(bundle)["arch"], "arm64")
        info["CFBundleShortVersionString"] = "0.0.0"
        plist.write_bytes(plistlib.dumps(info))
        with self.assertRaises(ValueError):
            verify_mac(bundle)

    def test_binary_arch_is_measured_not_guessed_from_filename(self):
        binary = self.root / "misleading-arm64.exe"
        header = bytearray(70)
        header[:2] = b"MZ"
        struct.pack_into("<I", header, 60, 64)
        header[64:68] = b"PE\0\0"
        struct.pack_into("<H", header, 68, 0x8664)
        binary.write_bytes(header)
        self.assertEqual(binary_arch(binary, "windows"), "x64")
        header = bytearray(64)
        header[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<H", header, 18, 62)
        binary.write_bytes(header)
        self.assertEqual(binary_arch(binary, "linux"), "x64")

    def test_windows_version_resource_uses_canonical_strings_and_numeric_version(self):
        resource = self.root / "version.txt"
        write_windows_resource(resource)
        text = resource.read_text()
        self.assertIn(f"'ProductVersion', '{VERSION}'", text)
        self.assertIn(f"'FileVersion', '{VERSION}'", text)
        self.assertIn("'OriginalFilename', 'local-file-renamer.exe'", text)
        self.assertIn(str(tuple(map(int, VERSION.split('.'))) + (0,)), text)

    def test_manifest_supports_independent_platform_versions_without_downgrades(self):
        old = self.record("1.13.0")
        linux = self.record("1.14.0", "linux", "deb")
        records = merge_records([old], [linux])
        self.assertEqual(len(records), 2)
        self.assertEqual(merge_records(records, [self.record("1.12.0")]), records)
        validate_manifest({"schemaVersion": 1, "appId": APP_ID, "name": APP_NAME, "downloads": records})

    def test_same_version_cannot_be_replaced_with_different_bytes(self):
        original = self.record()
        changed = {**original, "sha256": "b" * 64}
        with self.assertRaises(ValueError):
            merge_records([original], [changed])

    def test_manifest_rejects_placeholder_versions_wrong_urls_duplicates_and_hashes(self):
        base = {"schemaVersion": 1, "appId": APP_ID, "name": APP_NAME, "downloads": [self.record()]}
        for field, bad in (("version", "0.0.0"), ("url", "http://example.com/download.exe"), ("sha256", "placeholder"), ("arch", "universal")):
            with self.subTest(field=field):
                document = copy.deepcopy(base)
                document["downloads"][0][field] = bad
                with self.assertRaises(ValueError):
                    validate_manifest(document)
        base["downloads"].append(self.record())
        with self.assertRaises(ValueError):
            validate_manifest(base)

    def test_manifest_requires_native_metadata_to_match_record(self):
        artifact = {"filename": "test.exe", "version": VERSION, "os": "windows", "format": "exe",
                    "installedMetadata": {"ProductVersion": "0.0.0"}}
        with self.assertRaises(ValueError):
            check_installed_metadata(artifact)

    def test_draft_and_checksum_failure_leave_existing_manifest_untouched(self):
        output = self.root / "manifest.json"
        old = {"schemaVersion": 1, "appId": APP_ID, "name": APP_NAME, "downloads": [self.record()]}
        output.write_text(json.dumps(old))
        before = output.read_bytes()
        with patch("generate_sweet_suite_release.subprocess.check_output", return_value=json.dumps({"isDraft": True, "tagName": f"v{VERSION}"})):
            with self.assertRaises(ValueError):
                generate([f"v{VERSION}"], output)
        self.assertEqual(output.read_bytes(), before)

        with patch("generate_sweet_suite_release.subprocess.check_output", return_value=json.dumps({"isDraft": False, "tagName": f"v{VERSION}", "assets": []})):
            with self.assertRaises(ValueError):
                generate([f"v{VERSION}"], output)
        self.assertEqual(output.read_bytes(), before)

    def test_public_byte_checks_gate_atomic_manifest_publication(self):
        record = self.record()
        metadata = {"ProductName": APP_NAME, "ProductVersion": VERSION, "FileVersion": VERSION,
                    "OriginalFilename": "local-file-renamer.exe", "arch": "x64", "installer": False}
        filename = record["url"].rsplit("/", 1)[-1]
        report_url = f"{PREFIX}v{VERSION}/Package_Metadata_Windows.json"
        artifact = {**record, "filename": filename, "installedMetadata": metadata}
        report = json.dumps({"schemaVersion": 1, "appId": APP_ID, "artifacts": [artifact]}).encode()
        release = {"isDraft": False, "tagName": f"v{VERSION}", "assets": [
            {"name": "Package_Metadata_Windows.json", "url": report_url},
            {"name": filename, "url": record["url"], "digest": "sha256:" + record["sha256"]},
        ]}
        output = self.root / "manifest.json"
        output.write_text(json.dumps({"schemaVersion": 1, "appId": APP_ID, "name": APP_NAME, "downloads": [record]}))
        before = output.read_bytes()
        def download(url, **kwargs):
            return ("b" * 64, report) if url == report_url else ("b" * 64, b"")
        with patch("generate_sweet_suite_release.subprocess.check_output", return_value=json.dumps(release)), patch("generate_sweet_suite_release.read_public", side_effect=download):
            with self.assertRaisesRegex(ValueError, "checksum differs"):
                generate([f"v{VERSION}"], output)
        self.assertEqual(output.read_bytes(), before)
        def correct_download(url, **kwargs):
            return ("b" * 64, report) if url == report_url else (record["sha256"], b"")
        with patch("generate_sweet_suite_release.subprocess.check_output", return_value=json.dumps(release)), patch("generate_sweet_suite_release.read_public", side_effect=correct_download):
            document = generate([f"v{VERSION}"], output)
        self.assertEqual(document["downloads"], [record])
        self.assertEqual(json.loads(output.read_text()), document)
