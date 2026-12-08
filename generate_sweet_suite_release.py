"""Publish only release records bound to native metadata checks and public bytes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import ssl
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

import certifi

from release_metadata import APP_ID, APP_NAME, DEB_PACKAGE, MAC_BUNDLE_ID, REPO, validate_version

PREFIX = f"https://github.com/{REPO}/releases/download/"
PACKAGES = {
    ("macos", "arm64", "zip"): "macOS_Apple_Silicon.zip",
    ("windows", "x64", "exe"): "Windows_x64.exe",
    ("linux", "x64", "deb"): "Linux_Mint_amd64.deb",
    ("linux", "x64", "tar.gz"): "Linux_x64.tar.gz",
}
REPORTS = ("Package_Metadata_macOS.json", "Package_Metadata_Windows.json", "Package_Metadata_Linux.json")


def validate_record(record: dict) -> tuple:
    if not isinstance(record, dict) or set(record) - {"version", "os", "arch", "format", "url", "sha256", "variant"}:
        raise ValueError("Invalid download record fields")
    validate_version(record["version"])
    key = (record["os"], record["arch"], record["format"])
    if key not in PACKAGES:
        raise ValueError(f"Unverified platform or package format: {key}")
    if not isinstance(record["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"]):
        raise ValueError("Invalid SHA-256")
    url = record["url"]
    if not isinstance(url, str) or not url.startswith(PREFIX) or urlparse(url).query or urlparse(url).fragment:
        raise ValueError("Installer URL must be a direct public HTTPS release asset from this repository")
    expected = "Local_File_Renamer_v" + record["version"].replace(".", "_") + "_" + PACKAGES[key]
    if url.rsplit("/", 1)[-1] != expected:
        raise ValueError(f"Installer name/version mismatch: {url}")
    variant = record.get("variant", "")
    if not isinstance(variant, str):
        raise ValueError("Invalid variant")
    return (*key, variant)


def validate_manifest(document: dict) -> dict:
    if set(document) != {"schemaVersion", "appId", "name", "downloads"} or document["schemaVersion"] != 1 or document["appId"] != APP_ID or document["name"] != APP_NAME:
        raise ValueError("Invalid Sweet Suite manifest identity/schema")
    if not isinstance(document["downloads"], list) or not document["downloads"]:
        raise ValueError("No verified downloads")
    keys = [validate_record(record) for record in document["downloads"]]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate platform/architecture/format/edition record")
    return document


def check_installed_metadata(artifact: dict) -> None:
    version = validate_version(artifact["version"])
    metadata = artifact["installedMetadata"]
    system, format_name = artifact["os"], artifact["format"]
    if system == "macos":
        valid = (metadata.get("CFBundleIdentifier") == MAC_BUNDLE_ID and
                 metadata.get("CFBundleShortVersionString") == version and metadata.get("CFBundleVersion") == version and metadata.get("arch") == "arm64")
    elif system == "windows":
        valid = (metadata.get("ProductVersion") == version and metadata.get("FileVersion") == version and
                 metadata.get("ProductName") == APP_NAME and metadata.get("OriginalFilename") == "local-file-renamer.exe" and metadata.get("arch") == "x64")
    elif format_name == "deb":
        valid = metadata == {"Package": DEB_PACKAGE, "Version": version, "Architecture": "amd64"}
    else:
        valid = metadata == {"appId": APP_ID, "name": APP_NAME, "version": version}
    if not valid:
        raise ValueError(f"Installed metadata does not prove release version for {artifact['filename']}: {metadata}")


def read_public(url: str, *, collect: bool = False) -> tuple[str, bytes]:
    if not url.startswith(PREFIX):
        raise ValueError("Untrusted release URL")
    limit = 2_000_000 if collect else 512 * 1024 * 1024
    digest = hashlib.sha256()
    chunks, total = [], 0
    context = ssl.create_default_context(cafile=certifi.where())
    with urlopen(url, context=context, timeout=120) as response:
        if response.status != 200 or urlparse(response.url).scheme != "https":
            raise ValueError(f"Installer is not publicly downloadable over HTTPS: {url}")
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > limit:
                raise ValueError(f"Release asset exceeds limit: {url}")
            digest.update(chunk)
            if collect:
                chunks.append(chunk)
    return digest.hexdigest(), b"".join(chunks)


def merge_records(previous: list[dict], incoming: list[dict]) -> list[dict]:
    latest = {}
    for record in [*previous, *incoming]:
        key = validate_record(record)
        old = latest.get(key)
        version = tuple(map(int, record["version"].split(".")))
        if old:
            old_version = tuple(map(int, old["version"].split(".")))
            if version == old_version and record != old:
                raise ValueError("Refusing to change an existing version's URL or installer bytes")
            if version <= old_version:
                continue
        latest[key] = record
    return [latest[key] for key in sorted(latest)]


def generate(tags: list[str], output: Path) -> dict:
    previous = validate_manifest(json.loads(output.read_text(encoding="utf-8")))["downloads"] if output.exists() else []
    incoming, checked = [], {}
    for tag in tags:
        if not re.fullmatch(r"v[0-9]+(?:\.[0-9]+){2}", tag):
            raise ValueError("Release tags for canonical builds must use vMAJOR.MINOR.PATCH")
        release = json.loads(subprocess.check_output(["gh", "release", "view", tag, "--repo", REPO, "--json", "isDraft,tagName,assets"], text=True))
        if release["isDraft"] or release["tagName"] != tag:
            raise ValueError("Manifest generation requires a published release")
        assets = {asset["name"]: asset for asset in release["assets"]}
        found = False
        for report_name in REPORTS:
            if report_name not in assets:
                continue
            report_asset = assets[report_name]
            digest, data = read_public(report_asset["url"], collect=True)
            if report_asset.get("digest") and report_asset["digest"] != f"sha256:{digest}":
                raise ValueError("Published native metadata report digest mismatch")
            report = json.loads(data)
            if report.get("appId") != APP_ID or report.get("schemaVersion") != 1 or not report.get("artifacts"):
                raise ValueError("Invalid native metadata report")
            for artifact in report["artifacts"]:
                if artifact["version"] != tag[1:]:
                    raise ValueError("Native report version differs from release tag")
                check_installed_metadata(artifact)
                asset = assets[artifact["filename"]]
                record = {key: artifact[key] for key in ("version", "os", "arch", "format", "sha256")}
                record["url"] = asset["url"]
                validate_record(record)
                digest, _ = read_public(record["url"])
                if digest != record["sha256"] or (asset.get("digest") and asset["digest"] != f"sha256:{digest}"):
                    raise ValueError(f"Final published installer checksum differs from native verification: {asset['name']}")
                checked[record["url"]] = digest
                incoming.append(record)
                found = True
        if not found:
            raise ValueError("No verified native package reports in release")
    downloads = merge_records(previous, incoming)
    for record in downloads:
        if record["url"] not in checked:
            checked[record["url"]], _ = read_public(record["url"])
        if checked[record["url"]] != record["sha256"]:
            raise ValueError("Retained installer checksum changed")
    document = validate_manifest({"schemaVersion": 1, "appId": APP_ID, "name": APP_NAME, "downloads": downloads})
    # Do not replace an existing good manifest until every package and URL passes.
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(json.dumps(document, indent=2) + "\n")
    try:
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return document


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-tag", action="append", required=True)
    parser.add_argument("--output", type=Path, default=Path("docs/sweet-suite-release.json"))
    arguments = parser.parse_args()
    print(json.dumps(generate(arguments.release_tag, arguments.output), indent=2))
