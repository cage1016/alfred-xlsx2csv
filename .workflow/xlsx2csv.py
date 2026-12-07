#!/usr/bin/env python3
"""Thin Alfred 6 wrapper for bidirectional Excel (.xlsx) <-> CSV conversion via gridcraft-cli."""

from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
from typing import Any

GRIDCRAFT_RELEASES_URL = "https://github.com/storytold/gridcraft/releases"


def emit_alfred_vars(**variables: str) -> None:
    payload = {"alfredworkflow": {"variables": variables}}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    sys.stdout.flush()


def emit_error(message: str) -> None:
    emit_alfred_vars(error=message)


def resolve_gridcraft_cli() -> str | None:
    configured = os.environ.get("GRIDCRAFT_CLI", "").strip()
    if configured:
        expanded = os.path.expanduser(configured)
        if os.path.isfile(expanded) and os.access(expanded, os.X_OK):
            return expanded
        found = shutil.which(expanded)
        if found:
            return found
        return None

    home = os.path.expanduser("~")
    search_dirs = [
        os.path.join(home, ".local", "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        os.path.join(home, ".cargo", "bin"),
    ]
    existing_path = os.environ.get("PATH", "")
    combined_path = os.pathsep.join(
        [*search_dirs, *([existing_path] if existing_path else [])]
    )
    found = shutil.which("gridcraft-cli", path=combined_path)
    if found:
        return found

    app_bundle_bin = "/Applications/GridCraft.app/Contents/MacOS/gridcraft-cli"
    if os.path.isfile(app_bundle_bin) and os.access(app_bundle_bin, os.X_OK):
        return app_bundle_bin

    return None


def parse_delimiter(raw: str | None) -> str:
    if raw is None:
        return "auto"
    if raw == "\t":
        return "\t"
    trimmed = raw.strip()
    if not trimmed:
        return "auto"
    lower = trimmed.lower()
    if lower == "auto":
        return "auto"
    if lower in {"\\t", "tab", "tsv"}:
        return "\t"
    if lower in {"comma", ","}:
        return ","
    if lower in {"semicolon", ";"}:
        return ";"
    return trimmed[0]


def get_delimiter(override: str | None = None) -> str:
    if override is not None:
        return parse_delimiter(override)
    raw = os.environ.get("DELIMITER", "auto")
    if raw.strip().lower() == "custom":
        custom = os.environ.get("CUSTOM_DELIMITER", "")
        parsed = parse_delimiter(custom)
        return "," if parsed == "auto" else parsed
    return parse_delimiter(raw)


def detect_csv_delimiter(src: pathlib.Path) -> str:
    if src.suffix.lower() == ".tsv":
        return "\t"
    try:
        with src.open("r", encoding="utf-8-sig", newline="") as fin:
            sample = fin.read(8192)
    except (OSError, UnicodeDecodeError):
        return ","

    if not sample.strip():
        return ","

    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
        if dialect.delimiter in {",", "\t", ";"}:
            return dialect.delimiter
    except csv.Error:
        pass

    # Fallback: count candidates in the first non-empty line
    for line in sample.splitlines():
        if line.strip():
            counts = {d: line.count(d) for d in (",", "\t", ";")}
            best = max(counts, key=lambda d: counts[d])
            return best if counts[best] > 0 else ","
    return ","


def run_gridcraft(cli_path: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [cli_path, *args],
        capture_output=True,
        text=True,
        check=False,
    )


def get_workbook_info(cli_path: str, file_path: str) -> dict[str, Any]:
    proc = run_gridcraft(cli_path, ["info", file_path, "--json"])
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
        raise RuntimeError(f"Error opening Excel file: {detail}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Error parsing workbook metadata: {exc}") from exc


def missing_cli_message() -> str:
    configured = os.environ.get("GRIDCRAFT_CLI", "").strip()
    if configured:
        return (
            f"gridcraft-cli not found at '{configured}'. "
            f"Check GRIDCRAFT_CLI or install from {GRIDCRAFT_RELEASES_URL}"
        )
    return (
        "gridcraft-cli is not installed. "
        f"Install it from {GRIDCRAFT_RELEASES_URL} and place it in ~/.local/bin or /opt/homebrew/bin."
    )


def rewrite_csv_delimiter(src_csv: pathlib.Path, dst_csv: pathlib.Path, delimiter: str) -> None:
    with src_csv.open("r", encoding="utf-8-sig", newline="") as fin:
        reader = csv.reader(fin, delimiter=",")
        with dst_csv.open("w", encoding="utf-8", newline="") as fout:
            writer = csv.writer(fout, delimiter=delimiter, lineterminator="\n")
            for row in reader:
                writer.writerow(row)


def cmd_convert(args: argparse.Namespace) -> int:
    if not args.file:
        emit_error("No file specified")
        return 0

    src = pathlib.Path(args.file)
    if not src.is_file():
        emit_error(f"File not found: {src}")
        return 0

    cli_path = resolve_gridcraft_cli()
    if not cli_path:
        emit_error(missing_cli_message())
        return 0

    try:
        info = get_workbook_info(cli_path, str(src))
    except RuntimeError as exc:
        emit_error(str(exc))
        return 0

    sheets = info.get("sheets") or []
    if not sheets:
        emit_error("Excel file contains no sheets")
        return 0

    sheet_index = args.index
    if sheet_index == -1:
        if len(sheets) > 1:
            emit_alfred_vars(file=str(src), action="choose_sheet")
            return 0
        sheet_index = 0

    if sheet_index < 0 or sheet_index >= len(sheets):
        emit_error(f"Invalid sheet index: {sheet_index}")
        return 0

    sheet_name = str(sheets[sheet_index].get("name", ""))
    raw_delimiter = get_delimiter(args.delimiter)
    delimiter = "," if raw_delimiter == "auto" else raw_delimiter
    out_csv = src.with_suffix(".csv")

    if delimiter == ",":
        proc = run_gridcraft(
            cli_path,
            ["convert", str(src), str(out_csv), "--sheet", sheet_name],
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
            emit_error(f"Error converting Excel to CSV: {detail}")
            return 0
    else:
        with tempfile.TemporaryDirectory(prefix="alfred-xlsx2csv-") as tmpdir:
            tmp_csv = pathlib.Path(tmpdir) / "export.csv"
            proc = run_gridcraft(
                cli_path,
                ["convert", str(src), str(tmp_csv), "--sheet", sheet_name],
            )
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
                emit_error(f"Error converting Excel to CSV: {detail}")
                return 0
            try:
                rewrite_csv_delimiter(tmp_csv, out_csv, delimiter)
            except OSError as exc:
                emit_error(f"Error writing CSV file: {exc}")
                return 0

    emit_alfred_vars(file=str(src), csvfile=str(out_csv), action="")
    return 0


def cmd_list_sheets(args: argparse.Namespace) -> int:
    cli_path = resolve_gridcraft_cli()
    if not cli_path:
        feedback = {
            "items": [
                {
                    "title": "gridcraft-cli is not installed",
                    "subtitle": f"Install from {GRIDCRAFT_RELEASES_URL} (⌘C to copy URL)",
                    "valid": False,
                    "quicklookurl": GRIDCRAFT_RELEASES_URL,
                    "text": {
                        "copy": GRIDCRAFT_RELEASES_URL,
                        "largetype": missing_cli_message(),
                    },
                }
            ]
        }
        sys.stdout.write(json.dumps(feedback, ensure_ascii=False))
        return 0

    file_path = args.file
    if not file_path or not os.path.isfile(file_path):
        feedback = {
            "items": [
                {
                    "title": "Excel file not found",
                    "subtitle": file_path or "No file specified",
                    "valid": False,
                }
            ]
        }
        sys.stdout.write(json.dumps(feedback, ensure_ascii=False))
        return 0

    try:
        info = get_workbook_info(cli_path, file_path)
    except RuntimeError as exc:
        feedback = {
            "items": [
                {
                    "title": "Failed to read Excel sheets",
                    "subtitle": str(exc),
                    "valid": False,
                }
            ]
        }
        sys.stdout.write(json.dumps(feedback, ensure_ascii=False))
        return 0

    query = " ".join(args.query).strip().lower()
    items: list[dict[str, Any]] = []
    for idx, sheet in enumerate(info.get("sheets") or []):
        name = str(sheet.get("name", f"Sheet{idx + 1}"))
        if query and query not in name.lower() and query not in str(idx + 1):
            continue
        used_range = sheet.get("usedRange") or ""
        cells = sheet.get("cells")
        meta = f" ({used_range}, {cells} cells)" if used_range and cells is not None else ""
        items.append(
            {
                "title": f"{idx + 1} - {name}",
                "subtitle": f"⇧, ↩ Convert sheet '{name}' to CSV{meta}",
                "arg": str(idx),
                "quicklookurl": file_path,
                "valid": True,
            }
        )

    if not items:
        items.append(
            {
                "title": "No matching sheets",
                "subtitle": "Try a different query?",
                "valid": False,
            }
        )

    sys.stdout.write(json.dumps({"items": items}, ensure_ascii=False))
    return 0


def cmd_csv2xlsx(args: argparse.Namespace) -> int:
    if not args.file:
        emit_error("No file specified")
        return 0

    src = pathlib.Path(args.file)
    if not src.is_file():
        emit_error(f"File not found: {src}")
        return 0

    cli_path = resolve_gridcraft_cli()
    if not cli_path:
        emit_error(missing_cli_message())
        return 0

    raw_delimiter = get_delimiter(args.delimiter)
    delimiter = detect_csv_delimiter(src) if raw_delimiter == "auto" else raw_delimiter
    out_xlsx = src.with_suffix(".xlsx")

    if delimiter == ",":
        proc = run_gridcraft(cli_path, ["convert", str(src), str(out_xlsx)])
    else:
        # Normalize BOM and custom delimiter into a clean UTF-8 CSV before converting,
        # ensuring consistent Sheet1 layout and full BOM/quoting fidelity across delimiters.
        with tempfile.TemporaryDirectory(prefix="alfred-csv2xlsx-") as tmpdir:
            tmp_csv = pathlib.Path(tmpdir) / "normalized.csv"
            try:
                with src.open("r", encoding="utf-8-sig", newline="") as fin:
                    reader = csv.reader(fin, delimiter=delimiter)
                    with tmp_csv.open("w", encoding="utf-8", newline="") as fout:
                        writer = csv.writer(fout, delimiter=",", lineterminator="\n")
                        for row in reader:
                            writer.writerow(row)
            except (OSError, UnicodeDecodeError, csv.Error) as exc:
                emit_error(f"Error reading CSV file: {exc}")
                return 0
            proc = run_gridcraft(cli_path, ["convert", str(tmp_csv), str(out_xlsx)])

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
        emit_error(f"Error converting CSV to Excel: {detail}")
        return 0

    emit_alfred_vars(file=str(src), csvfile=str(out_xlsx), action="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Alfred Excel <-> CSV converter")
    sub = parser.add_subparsers(dest="command", required=True)

    p_convert = sub.add_parser("convert", help="Convert XLSX to CSV")
    p_convert.add_argument("-i", "--index", type=int, default=-1, help="0-based sheet index")
    p_convert.add_argument("-d", "--delimiter", default=None, help="Override delimiter")
    p_convert.add_argument("file", nargs="?", default="", help="Path to .xlsx file")
    p_convert.set_defaults(func=cmd_convert)

    p_list = sub.add_parser("list-sheets", help="List sheets in an XLSX file")
    p_list.add_argument("-f", "--file", required=True, help="Path to .xlsx file")
    p_list.add_argument("query", nargs="*", help="Optional filter query")
    p_list.set_defaults(func=cmd_list_sheets)

    p_csv2xlsx = sub.add_parser("csv2xlsx", help="Convert CSV to XLSX")
    p_csv2xlsx.add_argument("-d", "--delimiter", default=None, help="Override delimiter")
    p_csv2xlsx.add_argument("file", nargs="?", default="", help="Path to .csv file")
    p_csv2xlsx.set_defaults(func=cmd_csv2xlsx)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
