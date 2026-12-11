"""Canonical installed-version metadata and native package verification."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import struct
import subprocess
import tempfile
from pathlib import Path

APP_ID = "local-file-renamer"
APP_NAME = "Local File Renamer"
# Retain the public v1.12 identity verbatim, rather than changing installed app identity.
MAC_BUNDLE_ID = "Local File Renamer V1_12"
DEB_PACKAGE = "local-file-renamer"
REPO = "MichaelBrandonFalk/Local-File-Renamer"


def validate_version(version: str) -> str:
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version) or version == "0.0.0":
        raise ValueError("VERSION must be a non-placeholder MAJOR.MINOR.PATCH version")
    if any(int(part) > 65535 for part in version.split(".")):
        raise ValueError("Version components must fit Windows version-resource fields")
    return version


def read_version(path: Path | None = None) -> str:
    return validate_version((path or Path(__file__).with_name("VERSION")).read_text(encoding="utf-8").strip())


VERSION = read_version()


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_sidecar(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "app-version.json").write_text(json.dumps({
        "appId": APP_ID, "name": APP_NAME, "version": VERSION,
    }, indent=2) + "\n", encoding="utf-8")


def verify_sidecar(directory: Path) -> dict:
    data = json.loads((directory / "app-version.json").read_text(encoding="utf-8"))
    if data != {"appId": APP_ID, "name": APP_NAME, "version": VERSION}:
        raise ValueError(f"Invalid installed version sidecar: {data}")
    return data


def binary_arch(path: Path, system: str) -> str:
    with path.open("rb") as handle:
        header = handle.read(64)
        if system == "macos":
            if header[:4] != b"\xcf\xfa\xed\xfe":
                raise ValueError("Expected a thin 64-bit little-endian Mach-O executable")
            machine = struct.unpack_from("<I", header, 4)[0]
            architectures = {0x0100000C: "arm64", 0x01000007: "x64"}
        elif system == "linux":
            if header[:6] != b"\x7fELF\x02\x01":
                raise ValueError("Expected a 64-bit little-endian ELF executable")
            machine = struct.unpack_from("<H", header, 18)[0]
            architectures = {62: "x64", 183: "arm64"}
        elif system == "windows":
            if header[:2] != b"MZ":
                raise ValueError("Expected a Windows PE executable")
            handle.seek(struct.unpack_from("<I", header, 60)[0])
            signature = handle.read(6)
            if signature[:4] != b"PE\0\0":
                raise ValueError("Invalid PE signature")
            machine = struct.unpack_from("<H", signature, 4)[0]
            architectures = {0x8664: "x64", 0xAA64: "arm64"}
        else:
            raise ValueError(f"Unsupported binary system: {system}")
    if machine not in architectures:
        raise ValueError(f"Unsupported machine type: {machine}")
    return architectures[machine]


def verify_mac(bundle: Path) -> dict:
    info = plistlib.loads((bundle / "Contents" / "Info.plist").read_bytes())
    expected = {"CFBundleIdentifier": MAC_BUNDLE_ID, "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION}
    for key, value in expected.items():
        if info.get(key) != value:
            raise ValueError(f"Incorrect {key}: {info.get(key)!r}, expected {value!r}")
    executable = bundle / "Contents" / "MacOS" / info["CFBundleExecutable"]
    if binary_arch(executable, "macos") != "arm64":
        raise ValueError("Mac release must be arm64")
    verify_sidecar(bundle / "Contents" / "Resources")
    return {**expected, "displayName": info["CFBundleDisplayName"], "arch": "arm64"}


def write_windows_resource(path: Path) -> None:
    version_tuple = tuple(int(part) for part in VERSION.split(".")) + (0,)
    strings = {"CompanyName": "Michael Brandon Falk", "FileDescription": APP_NAME,
               "FileVersion": VERSION, "InternalName": APP_ID, "OriginalFilename": "local-file-renamer.exe",
               "ProductName": APP_NAME, "ProductVersion": VERSION}
    entries = ",\n".join(f"StringStruct({key!r}, {value!r})" for key, value in strings.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={version_tuple!r}, prodvers={version_tuple!r}, "
        "mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)), "
        f"kids=[StringFileInfo([StringTable('040904B0', [{entries}])]), "
        "VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n", encoding="utf-8",
    )


def verify_windows(executable: Path) -> dict:
    env = {**os.environ, "LFR_METADATA_EXE": str(executable)}
    command = "$v=(Get-Item -LiteralPath $env:LFR_METADATA_EXE).VersionInfo; $v | Select-Object ProductName,ProductVersion,FileVersion,OriginalFilename | ConvertTo-Json -Compress"
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                            env=env, check=True, capture_output=True, text=True, timeout=30, creationflags=0x08000000)
    data = json.loads(result.stdout.lstrip("\ufeff"))
    if data.get("ProductVersion") != VERSION or data.get("FileVersion") != VERSION or data.get("ProductName") != APP_NAME:
        raise ValueError(f"Incorrect Windows version resource: {data}")
    if data.get("OriginalFilename") != "local-file-renamer.exe" or binary_arch(executable, "windows") != "x64":
        raise ValueError(f"Incorrect Windows identity or architecture: {data}")
    return {**data, "arch": "x64", "installer": False}


def artifact_record(path: Path, system: str, arch: str, format_name: str, metadata: dict) -> dict:
    return {"filename": path.name, "version": VERSION, "os": system, "arch": arch,
            "format": format_name, "sha256": sha256(path), "installedMetadata": metadata}


def write_report(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schemaVersion": 1, "appId": APP_ID, "artifacts": records}, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("sidecar", "verify-mac", "mac-report"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--artifact", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.operation == "sidecar":
        write_sidecar(args.path)
    else:
        metadata = verify_mac(args.path)
        print(json.dumps(metadata, indent=2))
        if args.operation == "mac-report":
            if not args.artifact or not args.report:
                parser.error("mac-report requires --artifact and --report")
            with tempfile.TemporaryDirectory(prefix="renamer-zip-check-") as directory:
                subprocess.run(["ditto", "-x", "-k", str(args.artifact), directory], check=True)
                extracted = Path(directory) / args.path.name
                subprocess.run(["codesign", "--verify", "--deep", "--strict", str(extracted)], check=True)
                metadata = verify_mac(extracted)
            write_report(args.report, [artifact_record(args.artifact, "macos", "arm64", "zip", metadata)])


if __name__ == "__main__":
    main()
