from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

WORKFLOW_DIR = pathlib.Path(__file__).resolve().parent.parent / ".workflow"
sys.path.insert(0, str(WORKFLOW_DIR))

import xlsx2csv  # noqa: E402


class DelimiterParsingTests(unittest.TestCase):
    def test_defaults_and_aliases(self) -> None:
        self.assertEqual(xlsx2csv.parse_delimiter(None), ",")
        self.assertEqual(xlsx2csv.parse_delimiter(""), ",")
        self.assertEqual(xlsx2csv.parse_delimiter("   "), ",")
        self.assertEqual(xlsx2csv.parse_delimiter(","), ",")
        self.assertEqual(xlsx2csv.parse_delimiter(";"), ";")
        self.assertEqual(xlsx2csv.parse_delimiter("semicolon"), ";")
        self.assertEqual(xlsx2csv.parse_delimiter("\t"), "\t")
        self.assertEqual(xlsx2csv.parse_delimiter("\\t"), "\t")
        self.assertEqual(xlsx2csv.parse_delimiter("tab"), "\t")
        self.assertEqual(xlsx2csv.parse_delimiter("TAB"), "\t")


class MissingCliTests(unittest.TestCase):
    def test_missing_cli_convert_returns_friendly_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            f = pathlib.Path(td) / "sample.xlsx"
            f.write_bytes(b"dummy")
            with mock.patch.object(xlsx2csv, "resolve_gridcraft_cli", return_value=None):
                buf = []
                with mock.patch("sys.stdout.write", side_effect=buf.append):
                    rc = xlsx2csv.main(["convert", "--", str(f)])
            self.assertEqual(rc, 0)
            payload = json.loads("".join(buf))
            err = payload["alfredworkflow"]["variables"]["error"]
            self.assertIn("gridcraft-cli", err)
            self.assertIn("github.com/storytold/gridcraft/releases", err)

    def test_missing_cli_list_sheets_returns_valid_alfred_json(self) -> None:
        with mock.patch.object(xlsx2csv, "resolve_gridcraft_cli", return_value=None):
            buf = []
            with mock.patch("sys.stdout.write", side_effect=buf.append):
                rc = xlsx2csv.main(["list-sheets", "-f", "/tmp/does-not-matter.xlsx"])
        self.assertEqual(rc, 0)
        payload = json.loads("".join(buf))
        self.assertEqual(len(payload["items"]), 1)
        self.assertFalse(payload["items"][0]["valid"])
        self.assertIn("gridcraft-cli", payload["items"][0]["title"])


class IntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cli = xlsx2csv.resolve_gridcraft_cli()
        if not self.cli:
            self.skipTest("gridcraft-cli not installed in this environment")
        self.script = str(WORKFLOW_DIR / "xlsx2csv.py")

    def run_wrapper(self, args: list[str], env_extra: dict[str, str] | None = None) -> dict:
        env = os.environ.copy()
        if env_extra:
            env.update(env_extra)
        proc = subprocess.run(
            ["/usr/bin/python3", self.script, *args],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}")
        return json.loads(proc.stdout)

    def test_roundtrip_traditional_chinese_spaces_and_delimiters(self) -> None:
        for delim_env, delim_char, sample_rows in [
            (",", ",", [["姓名", "備註"], ["張三", "台北,信義區"]]),
            (";", ";", [["姓名", "備註"], ["李四", "高雄;左營區"]]),
            ("\\t", "\t", [["姓名", "備註"], ["王五", "台中\t西屯區"]]),
        ]:
            with self.subTest(delimiter=delim_env):
                with tempfile.TemporaryDirectory() as td:
                    td_path = pathlib.Path(td)
                    # Filename with spaces and Traditional Chinese
                    src_csv = td_path / "測試 報表 (2026).csv"
                    # Include UTF-8 BOM on input CSV
                    lines = []
                    for row in sample_rows:
                        escaped = [
                            f'"{c}"' if (delim_char in c or '"' in c) else c
                            for c in row
                        ]
                        lines.append(delim_char.join(escaped))
                    src_csv.write_bytes(("\ufeff" + "\n".join(lines) + "\n").encode("utf-8"))

                    # CSV -> XLSX
                    res1 = self.run_wrapper(["csv2xlsx", "--", str(src_csv)], {"DELIMITER": delim_env})
                    vars1 = res1["alfredworkflow"]["variables"]
                    self.assertNotIn("error", vars1)
                    out_xlsx = pathlib.Path(vars1["csvfile"])
                    self.assertTrue(out_xlsx.is_file())

                    # XLSX -> CSV (overwrite into a separate copy to compare)
                    copy_xlsx = td_path / "輸出 測試.xlsx"
                    copy_xlsx.write_bytes(out_xlsx.read_bytes())
                    res2 = self.run_wrapper(["convert", "-i", "-1", "--", str(copy_xlsx)], {"DELIMITER": delim_env})
                    vars2 = res2["alfredworkflow"]["variables"]
                    self.assertNotIn("error", vars2)
                    out_csv = pathlib.Path(vars2["csvfile"])
                    self.assertTrue(out_csv.is_file())
                    text = out_csv.read_text(encoding="utf-8")
                    self.assertNotIn("\ufeff", text)
                    self.assertIn(sample_rows[1][0], text)
                    self.assertIn(sample_rows[1][1], text)

    def test_empty_and_nonexistent_file(self) -> None:
        res_empty = self.run_wrapper(["convert"])
        self.assertIn("error", res_empty["alfredworkflow"]["variables"])

        res_missing = self.run_wrapper(["csv2xlsx", "--", "/tmp/definitely-missing-file-xyz.csv"])
        self.assertIn("error", res_missing["alfredworkflow"]["variables"])

    def test_multi_sheet_choose_and_list_sheets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = pathlib.Path(td)
            multi_xlsx = td_path / "multi.xlsx"
            # Create a multi-sheet workbook via gridcraft-cli
            proc = subprocess.run(
                [
                    self.cli,
                    "run",
                    "--cmd",
                    'data.fromTextCsv={"text":"標題,值\\n第一頁,100\\n","sheet":"第一頁"}',
                    "--cmd",
                    'data.fromTextCsv={"text":"標題,值\\n第二頁內容,200\\n","sheet":"第二頁"}',
                    "--out",
                    str(multi_xlsx),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)

            # 1. convert -i -1 should trigger choose_sheet
            res_choose = self.run_wrapper(["convert", "-i", "-1", "--", str(multi_xlsx)])
            vars_choose = res_choose["alfredworkflow"]["variables"]
            self.assertEqual(vars_choose.get("action"), "choose_sheet")
            self.assertEqual(vars_choose.get("file"), str(multi_xlsx))

            # 2. list-sheets should return sheets in deterministic workbook order
            res_list = self.run_wrapper(["list-sheets", "-f", str(multi_xlsx)])
            titles = [item["title"] for item in res_list["items"]]
            self.assertIn("第一頁", " ".join(titles))
            self.assertIn("第二頁", " ".join(titles))
            sheet2_item = next(item for item in res_list["items"] if "第二頁" in item["title"])
            self.assertEqual(sheet2_item["quicklookurl"], str(multi_xlsx))

            # 3. list-sheets filter query
            res_filtered = self.run_wrapper(["list-sheets", "-f", str(multi_xlsx), "--", "第二"])
            self.assertEqual(len(res_filtered["items"]), 1)
            self.assertIn("第二頁", res_filtered["items"][0]["title"])

            res_nomatch = self.run_wrapper(["list-sheets", "-f", str(multi_xlsx), "--", "nonexistent_sheet"])
            self.assertEqual(res_nomatch["items"][0]["title"], "No matching sheets")
            self.assertFalse(res_nomatch["items"][0]["valid"])

            # 4. convert -i <sheet2_idx> should export the second sheet
            res_sheet2 = self.run_wrapper(["convert", "-i", sheet2_item["arg"], "--", str(multi_xlsx)])
            out_csv = pathlib.Path(res_sheet2["alfredworkflow"]["variables"]["csvfile"])
            self.assertTrue(out_csv.is_file())
            self.assertIn("第二頁內容", out_csv.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
