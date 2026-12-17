from __future__ import annotations

import csv
import errno
import ntpath
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List
from xml.etree import ElementTree as ET


from release_metadata import APP_NAME, VERSION as APP_VERSION
CSV_HEADERS = ["folder_location", "current_name", "desired_name", "status"]
PLAN_EXTENSIONS = (".csv", ".xlsx")
XML_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
XML_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
XML_PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


class RenameError(ValueError):
    """Raised when a rename plan has invalid user input."""


class EmptyScanError(RenameError):
    def __init__(self, folder_location: str, recursive: bool) -> None:
        scope = "in this folder or its subfolders" if recursive else "directly in this folder"
        message = f"No files found {scope}:\n{folder_location}\n\nNo export was saved."
        if not recursive:
            message += " Enable Include subfolders to scan inside folders."
        super().__init__(message)


@dataclass
class RenameRow:
    folder_location: str
    current_name: str
    desired_name: str = ""
    status: str = ""

    @classmethod
    def from_mapping(cls, row: dict[str, str]) -> "RenameRow":
        return cls(
            folder_location=row.get("folder_location") or "",
            current_name=(row.get("current_name") or "").strip(),
            desired_name=(row.get("desired_name") or "").strip(),
            status=(row.get("status") or "").strip(),
        )

    def to_csv_row(self) -> dict[str, str]:
        return {
            "folder_location": self.folder_location,
            "current_name": self.current_name,
            "desired_name": self.desired_name,
            "status": self.status,
        }


def normalize_folder(folder_location: str) -> Path:
    if not folder_location.strip():
        raise RenameError("Choose a folder first.")
    folder = Path(folder_location).expanduser().absolute()
    try:
        mode = folder.stat().st_mode
    except FileNotFoundError as exc:
        raise RenameError(f"Folder does not exist: {folder}") from exc
    except OSError as exc:
        raise _scan_error(folder, exc) from exc
    if not stat.S_ISDIR(mode):
        raise RenameError(f"Not a folder: {folder}")
    return folder


def _scan_error(path: Path, exc: OSError) -> RenameError:
    if exc.errno in {errno.EACCES, errno.EPERM}:
        if sys.platform == "darwin":
            guidance = (
                "Choose the folder with Browse and allow access if macOS asks. "
                "If access is still blocked, check System Settings > Privacy & Security > "
                "Files and Folders for Local File Renamer."
            )
        else:
            guidance = "Choose a folder you can access, or check its read and write permissions in your file manager."
        return RenameError(
            f"Permission denied while reading:\n{path}\n\n{guidance}"
        )
    return RenameError(f"Could not read {path}: {exc}")


def validate_file_name(file_name: str, field_label: str) -> str:
    clean = file_name.strip()
    if not clean:
        raise RenameError(f"{field_label} is required.")
    if clean in {".", ".."}:
        raise RenameError(f"{field_label} cannot be {clean!r}.")
    if "\x00" in clean:
        raise RenameError(f"{field_label} cannot contain null characters.")
    if "/" in clean or (sys.platform == "win32" and "\\" in clean):
        raise RenameError(f"{field_label} must be a file name only, not a path.")
    if sys.platform == "win32" and (ntpath.isreserved(clean) or any(character in clean for character in '<>:"|?*')):
        raise RenameError(f"{field_label} is not a valid Windows file name: {clean!r}.")
    return clean


def scan_folder(folder_location: str, recursive: bool = False) -> List[RenameRow]:
    folder = normalize_folder(folder_location)
    pending = [folder]
    files = []
    # Explicit stat and scandir calls surface access failures instead of omitting files.
    while pending:
        current_folder = pending.pop()
        try:
            with os.scandir(current_folder) as entries:
                for entry in entries:
                    path = Path(entry.path)
                    try:
                        mode = entry.stat().st_mode
                    except FileNotFoundError:
                        continue
                    except OSError as exc:
                        raise _scan_error(path, exc) from exc
                    if stat.S_ISREG(mode):
                        files.append(path)
                    elif recursive and stat.S_ISDIR(mode) and not entry.is_symlink():
                        pending.append(path)
        except OSError as exc:
            raise _scan_error(current_folder, exc) from exc
    files.sort(key=lambda path: str(path).lower())

    return [
        RenameRow(
            folder_location=str(path.parent),
            current_name=path.name,
            desired_name="",
            status="",
        )
        for path in files
    ]


def write_scan_csv(folder_location: str, csv_path: str, recursive: bool = False) -> List[RenameRow]:
    rows = scan_folder(folder_location, recursive=recursive)
    if not rows:
        raise EmptyScanError(folder_location, recursive)
    write_rename_csv(csv_path, rows)
    return rows


def write_scan_plan(folder_location: str, plan_path: str, recursive: bool = False) -> List[RenameRow]:
    rows = scan_folder(folder_location, recursive=recursive)
    if not rows:
        raise EmptyScanError(folder_location, recursive)
    write_rename_plan(plan_path, rows)
    return rows


def load_rename_csv(csv_path: str) -> List[RenameRow]:
    path = Path(csv_path).expanduser()
    if not path.exists():
        raise RenameError(f"CSV does not exist: {path}")

    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        reader.fieldnames = [header.strip() for header in (reader.fieldnames or [])]
        destinations = _plan_destinations(reader.fieldnames)
        return [expanded for row in reader for expanded in _expand_plan_row(row, destinations)]


def _plan_destinations(headers: list[str]) -> list[str]:
    named = [header for header in headers if header]
    if len(named) != len(set(named)):
        raise RenameError("Plan columns need unique headers. Use desired_name, desired_name_2, desired_name_3, etc.")
    missing = [header for header in CSV_HEADERS[:2] if header not in headers]
    if missing:
        raise RenameError(f"Plan is missing required column(s): {', '.join(missing)}")
    destinations = [header for header in headers if header == "desired_name" or re.fullmatch(r"desired_name_[1-9][0-9]*", header)]
    if not destinations:
        raise RenameError("Plan is missing required column: desired_name (or numbered desired_name_1, desired_name_2, etc.).")
    return sorted(destinations, key=lambda name: 0 if name == "desired_name" else int(name.rsplit("_", 1)[1]))


def _expand_plan_row(mapping: dict, destinations: list[str]) -> list[RenameRow]:
    names = [(mapping.get(column) or "").strip() for column in destinations]
    populated = [name for name in names if name]
    return [RenameRow.from_mapping({**mapping, "desired_name": name}) for name in populated or [""]]


def requires_copy_mode(rows: Iterable[RenameRow]) -> bool:
    sources = set()
    for row in rows:
        if not row.desired_name.strip():
            continue
        source = os.path.normcase(os.path.abspath(os.path.expanduser(os.path.join(row.folder_location, row.current_name))))
        if source in sources:
            return True
        sources.add(source)
    return False


def load_rename_plan(plan_path: str) -> List[RenameRow]:
    path = Path(plan_path).expanduser()
    suffix = path.suffix.lower()

    if suffix == ".csv":
        return load_rename_csv(str(path))
    if suffix == ".xlsx":
        return load_rename_xlsx(str(path))

    raise RenameError("Rename plan must be a .csv or .xlsx file.")


def write_rename_csv(csv_path: str, rows: Iterable[RenameRow]) -> None:
    path = Path(csv_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_HEADERS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row.to_csv_row())


def write_rename_plan(plan_path: str, rows: Iterable[RenameRow]) -> None:
    path = Path(plan_path).expanduser()
    suffix = path.suffix.lower()

    if suffix == ".csv":
        write_rename_csv(str(path), rows)
        return
    if suffix == ".xlsx":
        write_rename_xlsx(str(path), rows)
        return

    raise RenameError("Rename plan must be saved as .csv or .xlsx.")


def load_rename_xlsx(xlsx_path: str) -> List[RenameRow]:
    path = Path(xlsx_path).expanduser()
    if not path.exists():
        raise RenameError(f"Spreadsheet does not exist: {path}")

    try:
        with zipfile.ZipFile(path, "r") as archive:
            sheet_path = _first_worksheet_path(archive)
            shared_strings = _read_shared_strings(archive)
            worksheet = ET.fromstring(archive.read(sheet_path))
    except (KeyError, ET.ParseError, zipfile.BadZipFile) as exc:
        raise RenameError(f"Could not read spreadsheet: {exc}") from exc

    table = _worksheet_to_table(worksheet, shared_strings)
    if not table:
        return []

    headers = [cell.strip() for cell in table[0]]
    destinations = _plan_destinations(headers)

    rows: List[RenameRow] = []
    for values in table[1:]:
        mapping = {header: values[index] if index < len(values) else "" for index, header in enumerate(headers)}
        if any((mapping.get(header) or "").strip() for header in [*CSV_HEADERS, *destinations]):
            rows.extend(_expand_plan_row(mapping, destinations))

    return rows


def write_rename_xlsx(xlsx_path: str, rows: Iterable[RenameRow]) -> None:
    path = Path(xlsx_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)

    row_values = [CSV_HEADERS]
    row_values.extend([[row.folder_location, row.current_name, row.desired_name, row.status] for row in rows])

    ET.register_namespace("", XML_MAIN_NS)
    ET.register_namespace("r", XML_REL_NS)

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _xlsx_content_types_xml())
        archive.writestr("_rels/.rels", _xlsx_root_rels_xml())
        archive.writestr("docProps/app.xml", _xlsx_app_xml())
        archive.writestr("docProps/core.xml", _xlsx_core_xml())
        archive.writestr("xl/workbook.xml", _xlsx_workbook_xml())
        archive.writestr("xl/_rels/workbook.xml.rels", _xlsx_workbook_rels_xml())
        archive.writestr("xl/styles.xml", _xlsx_styles_xml())
        archive.writestr("xl/worksheets/sheet1.xml", _xlsx_sheet_xml(row_values))


def rename_rows(rows: Iterable[RenameRow], allow_overwrite: bool = False) -> List[RenameRow]:
    rows = list(rows)
    if requires_copy_mode(rows):
        raise RenameError("This plan has multiple destinations for the same source. Enable Rename copies; no originals were renamed.")
    results: List[RenameRow] = []

    for row in rows:
        result = RenameRow(
            folder_location=row.folder_location,
            current_name=row.current_name,
            desired_name=row.desired_name,
            status="",
        )

        try:
            if not result.desired_name.strip():
                result.status = "Skipped: desired_name is blank"
            else:
                result.status = rename_one(
                    result.folder_location,
                    result.current_name,
                    result.desired_name,
                    allow_overwrite=allow_overwrite,
                )
                if result.status.startswith("Renamed"):
                    result.current_name = result.desired_name
                    result.desired_name = ""
        except Exception as exc:
            result.status = f"Error: {exc}"

        results.append(result)

    return results


def downloads_folder() -> Path:
    if sys.platform == "win32":
        import ctypes

        directory = ctypes.c_wchar_p()
        try:
            identifier = ctypes.create_string_buffer(uuid.UUID("374de290-123f-4565-9164-39c4925e467b").bytes_le)
            shell = ctypes.windll.shell32.SHGetKnownFolderPath
            shell.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
            shell.restype = ctypes.c_long
            if shell(ctypes.byref(identifier), 0, None, ctypes.byref(directory)) == 0 and directory.value:
                return Path(directory.value)
        except (OSError, AttributeError):
            pass
        finally:
            if directory:
                free = ctypes.windll.ole32.CoTaskMemFree
                free.argtypes = [ctypes.c_void_p]
                free(ctypes.cast(directory, ctypes.c_void_p))
    elif sys.platform.startswith("linux"):
        config = Path(os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")) / "user-dirs.dirs"
        try:
            for line in config.read_text(encoding="utf-8").splitlines():
                key, separator, value = line.partition("=")
                if separator and key.strip() == "XDG_DOWNLOAD_DIR":
                    values = shlex.split(value, comments=True)
                    if len(values) == 1:
                        value = values[0].replace("${HOME}", str(Path.home())).replace("$HOME", str(Path.home()))
                        if Path(value).is_absolute():
                            return Path(value)
        except (OSError, ValueError):
            pass
    return Path.home() / "Downloads"


def default_copy_output_folder() -> Path:
    name = f"Renamed Files {datetime.now():%Y-%m-%d %H-%M-%S}"
    parent = downloads_folder()
    folder = parent / name
    counter = 2
    while folder.exists() or folder.is_symlink():
        folder = parent / f"{name} ({counter})"
        counter += 1
    return folder


def copy_rows(
    rows: Iterable[RenameRow],
    output_folder: str,
    allow_overwrite: bool = False,
) -> List[RenameRow]:
    if not output_folder.strip():
        raise RenameError("Choose an output folder for the renamed copies.")
    rows = list(rows)
    output = Path(output_folder).expanduser().resolve()
    source_folders = {
        Path(row.folder_location).expanduser().resolve()
        for row in rows if row.folder_location.strip()
    }
    if output in source_folders:
        raise RenameError("Choose an output folder different from the source folders. Originals must stay in place.")
    if any(row.desired_name.strip() for row in rows):
        output.mkdir(parents=True, exist_ok=True)

    results: List[RenameRow] = []
    for row in rows:
        result = RenameRow(row.folder_location, row.current_name, row.desired_name)
        try:
            if not row.desired_name.strip():
                result.status = "Skipped: desired_name is blank"
            else:
                source_folder = normalize_folder(row.folder_location)
                current = validate_file_name(row.current_name, "current_name")
                desired = validate_file_name(row.desired_name, "desired_name")
                source = source_folder / current
                target = output / desired
                try:
                    mode = source.stat().st_mode
                except FileNotFoundError:
                    result.status = "Not found"
                else:
                    if not stat.S_ISREG(mode):
                        result.status = "Skipped: source is not a file"
                    elif _is_same_file(source, target):
                        result.status = "Skipped: output is the original file"
                    else:
                        result.status = _copy_file(source, target, allow_overwrite)
        except Exception as exc:
            result.status = f"Error: {exc}"
        results.append(result)
    return results


def _copy_file(source: Path, target: Path, allow_overwrite: bool) -> str:
    if allow_overwrite:
        # Finish the copy before replacing an existing destination or its symlink.
        with tempfile.NamedTemporaryFile(prefix=".rename_copy_", dir=target.parent, delete=False) as handle:
            temporary = Path(handle.name)
        try:
            shutil.copy2(source, temporary)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    else:
        created = False
        try:
            with source.open("rb") as input_handle, target.open("xb") as output_handle:
                created = True
                shutil.copyfileobj(input_handle, output_handle)
            shutil.copystat(source, target)
        except FileExistsError:
            return "Skipped: desired_name already exists in output folder"
        except Exception:
            if created:
                target.unlink(missing_ok=True)
            raise
    return f"Copied: {source.name} -> {target}"


def write_copy_results(plan_path: str, output_folder: str, rows: Iterable[RenameRow]) -> Path:
    plan = Path(plan_path)
    output = Path(output_folder).expanduser().resolve()
    result_path = output / f"{plan.stem}_results{plan.suffix}"
    counter = 2
    while result_path.exists() or result_path.is_symlink():
        result_path = output / f"{plan.stem}_results_{counter}{plan.suffix}"
        counter += 1
    write_rename_plan(str(result_path), rows)
    return result_path


def rename_one(
    folder_location: str,
    current_name: str,
    desired_name: str,
    allow_overwrite: bool = False,
) -> str:
    folder = normalize_folder(folder_location)
    current = validate_file_name(current_name, "current_name")
    desired = validate_file_name(desired_name, "desired_name")

    source = folder / current
    target = folder / desired

    if current == desired:
        return "Skipped: current_name already matches desired_name"
    if not source.exists():
        return "Not found"
    if not source.is_file():
        return "Skipped: source is not a file"

    if target.exists():
        if _is_same_file(source, target):
            _rename_case_only(source, target)
            return f"Renamed: {current} -> {desired}"
        if not allow_overwrite:
            return "Skipped: desired_name already exists"
        target.unlink()

    source.rename(target)
    return f"Renamed: {current} -> {desired}"


def _is_same_file(left: Path, right: Path) -> bool:
    try:
        return left.samefile(right)
    except OSError:
        return False


def _rename_case_only(source: Path, target: Path) -> None:
    if source.name == target.name:
        return

    temp_name = f".rename_tmp_{uuid.uuid4().hex}_{source.name}"
    temp = source.with_name(temp_name)
    source.rename(temp)
    temp.rename(target)


def _first_worksheet_path(archive: zipfile.ZipFile) -> str:
    try:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    except KeyError:
        return "xl/worksheets/sheet1.xml"

    sheet = workbook.find(f".//{{{XML_MAIN_NS}}}sheet")
    if sheet is None:
        return "xl/worksheets/sheet1.xml"

    rel_id = sheet.attrib.get(f"{{{XML_REL_NS}}}id")
    if not rel_id:
        return "xl/worksheets/sheet1.xml"

    for rel in rels.findall(f"{{{XML_PACKAGE_REL_NS}}}Relationship"):
        if rel.attrib.get("Id") == rel_id:
            target = rel.attrib.get("Target", "worksheets/sheet1.xml")
            if target.startswith("/"):
                return target.lstrip("/")
            return "xl/" + target.lstrip("/")

    return "xl/worksheets/sheet1.xml"


def _read_shared_strings(archive: zipfile.ZipFile) -> List[str]:
    try:
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    except KeyError:
        return []

    strings: List[str] = []
    for item in root.findall(f"{{{XML_MAIN_NS}}}si"):
        strings.append("".join(text.text or "" for text in item.findall(f".//{{{XML_MAIN_NS}}}t")))
    return strings


def _worksheet_to_table(root: ET.Element, shared_strings: List[str]) -> List[List[str]]:
    table: List[List[str]] = []

    for row in root.findall(f".//{{{XML_MAIN_NS}}}row"):
        values: List[str] = []
        for cell in row.findall(f"{{{XML_MAIN_NS}}}c"):
            cell_ref = cell.attrib.get("r", "")
            index = _cell_column_index(cell_ref)
            while len(values) < index:
                values.append("")
            values.append(_xlsx_cell_value(cell, shared_strings))
        table.append(values)

    return table


def _xlsx_cell_value(cell: ET.Element, shared_strings: List[str]) -> str:
    cell_type = cell.attrib.get("t")

    if cell_type == "inlineStr":
        return "".join(text.text or "" for text in cell.findall(f".//{{{XML_MAIN_NS}}}t"))

    value = cell.find(f"{{{XML_MAIN_NS}}}v")
    raw = value.text if value is not None and value.text is not None else ""

    if cell_type == "s":
        try:
            return shared_strings[int(raw)]
        except (ValueError, IndexError):
            return ""

    return raw


def _cell_column_index(cell_ref: str) -> int:
    letters = "".join(char for char in cell_ref if char.isalpha()).upper()
    if not letters:
        return 0

    index = 0
    for char in letters:
        index = index * 26 + (ord(char) - ord("A") + 1)
    return index - 1


def _column_name(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(ord("A") + remainder) + name
    return name


def _xlsx_sheet_xml(rows: List[List[str]]) -> str:
    root = ET.Element(f"{{{XML_MAIN_NS}}}worksheet")
    sheet_data = ET.SubElement(root, f"{{{XML_MAIN_NS}}}sheetData")

    for row_index, row_values in enumerate(rows, start=1):
        row_el = ET.SubElement(sheet_data, f"{{{XML_MAIN_NS}}}row", {"r": str(row_index)})
        for col_index, value in enumerate(row_values):
            cell_ref = f"{_column_name(col_index)}{row_index}"
            cell_el = ET.SubElement(row_el, f"{{{XML_MAIN_NS}}}c", {"r": cell_ref, "t": "inlineStr"})
            inline = ET.SubElement(cell_el, f"{{{XML_MAIN_NS}}}is")
            text = ET.SubElement(inline, f"{{{XML_MAIN_NS}}}t")
            text.text = str(value)
            if text.text != text.text.strip():
                text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")

    return _xml_bytes(root)


def _xlsx_content_types_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""


def _xlsx_root_rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""


def _xlsx_workbook_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Rename Plan" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>"""


def _xlsx_workbook_rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""


def _xlsx_styles_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="1"><font><sz val="11"/><name val="Aptos"/></font></fonts>
  <fills count="1"><fill><patternFill patternType="none"/></fill></fills>
  <borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
</styleSheet>"""


def _xlsx_app_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>Local File Renamer</Application>
</Properties>"""


def _xlsx_core_xml() -> str:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:creator>Local File Renamer</dc:creator>
  <cp:lastModifiedBy>Local File Renamer</cp:lastModifiedBy>
  <dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>
</cp:coreProperties>"""


def _xml_bytes(root: ET.Element) -> str:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
