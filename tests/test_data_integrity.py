"""Synthetic data fidelity checks. Fixtures are generated only in disposable test folders."""

import io
import json
import shutil
import sys
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import h5py
import numpy as np
import pandas as pd
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills" if (ROOT / "skills/scientific-plotting").is_dir() else ROOT) / "scientific-plotting"
sys.path[:0] = [str(ROOT / "examples"), str(SKILL / "scripts")]

import inspect_data as reader
import generate_figures as gallery
import matplotlib.pyplot as plt
from matplotlib.path import Path as ArtistPath
from plot_utils import group_styles, publication_style

TIMES = [1700000000000000002, None, 1700000000000000001, 1700000000000000003]


class SyntheticFixture(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / ".test-scratch" / uuid4().hex
        self.folder.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.folder)

    def fixture(self, name, content):
        path = self.folder / ("synthetic_" + name)
        path.write_bytes(content.encode("utf-8"))
        self.addCleanup(self.assert_bytes, path, content.encode("utf-8"))
        return path

    def assert_bytes(self, path, content):
        self.assertEqual(path.read_bytes(), content)

    def cli(self, *args):
        output = io.StringIO()
        with patch.object(sys, "argv", ["inspect_data.py", *map(str, args)]), redirect_stdout(output):
            status = reader.main()
        return status, json.loads(output.getvalue())


class DataIntegrityTests(SyntheticFixture):
    def test_csv_preserves_sample_groups_and_explicit_text(self):
        path = self.fixture("samples.csv", "sample,value,code,flag\n001,1.2,33,TRUE\n1,1.2,33,true\n01,0.7,1,False\n")
        tables, info = reader.read_tables(path, text_columns=["code"])
        frame = tables["table"]
        self.assertEqual(frame["sample"].tolist(), ["001", "1", "01"])
        self.assertEqual(frame["code"].tolist(), ["33", "33", "1"])
        self.assertEqual(frame["flag"].tolist(), ["TRUE", "true", "False"])
        self.assertEqual(reader.profile_table(frame)["duplicate_rows_after_first"], 0)
        self.assertEqual(info["text_columns"]["code"], "requested")
        fields = reader.profile_table(frame)["fields"]
        for column in (0, 2, 3):
            self.assertEqual(fields[column]["role"], "text")
            self.assertNotIn("min", fields[column])
        self.assertEqual(fields[0]["distinct_observed"], 3)
        self.assertEqual(fields[0]["examples"], ["001", "1", "01"])
        with self.assertRaisesRegex(ValueError, "Unknown text column"):
            reader.read_tables(path, text_columns=["mistyped"])

    def test_excel_text_errors_blank_and_no_cached_value(self):
        file = self.folder / "synthetic.xlsx"
        book = Workbook()
        s = book.active
        s.title = "measurements"
        for row in [["sample", "I", "I"], ["001", 1.2, "=B2*2"], ["1", 1.2, "#DIV/0!"], ["01", 0.7, None]]:
            s.append(row)
        formulas = book.create_sheet("derived")
        formulas.append(["value"])
        formulas.append(["=1+1"])
        formulas.append(["=3+2"])
        padded = book.create_sheet("display")
        padded.append(["code"])
        padded.append([7])
        padded["A2"].number_format = "000"
        book.save(file)
        before = reader.sha256_file(file)
        tables, info = reader.read_tables(file)
        frame = tables[s.title]
        self.assertEqual(frame["sample"].tolist(), ["001", "1", "01"])
        self.assertNotIn("median", reader.profile_table(frame)["fields"][0])
        self.assertEqual(len(tables["derived"]), 2)
        self.assertTrue(tables["derived"]["value"].isna().all())
        diag = info["worksheets"][s.title]
        self.assertEqual(diag["original_first_record"], ["sample", "I", "I"])
        self.assertEqual(diag["columns"], ["sample", "I", "I.1"])
        self.assertEqual(diag["blank_examples"], ["C4"])
        self.assertEqual(diag["cells"], [{"cell": "C2", "kind": "uncached_formula"},
                                         {"cell": "C3", "kind": "error", "code": "#DIV/0!"}])
        self.assertEqual(info["worksheets"]["display"]["cells"][0]["format"], "000")
        self.assertEqual(reader.sha256_file(file), before)

    def test_nullable_integers_csv_and_json(self):
        csv = self.fixture("nullable.csv", "timestamp_ns,run\n" + "".join(
            f"{v if v is not None else ''},{i}\n" for i, v in enumerate(TIMES)))
        j = self.fixture("nullable.json", json.dumps([{"timestamp_ns": v} for v in TIMES]))
        for path in (csv, j):
            with self.subTest(ext=path.suffix):
                frame = next(iter(reader.read_tables(path)[0].values()))
                values = frame["timestamp_ns"]
                self.assertEqual(values.isna().tolist(), [False, True, False, False])
                self.assertEqual(values.dropna().tolist(), [TIMES[0], TIMES[2], TIMES[3]])
                data = reader.profile_table(frame)["fields"][0]
                self.assertEqual(data["distinct_observed"], 3)
                self.assertFalse(data["monotonic_non_decreasing"])
                self.assertFalse(data["monotonic_non_increasing"])
                self.assertEqual(data["min_exact"], str(TIMES[2]))
                self.assertEqual(data["max_exact"], str(TIMES[3]))

    def test_long_decimals_match_scientific_notation(self):
        values = [Decimal(number).scaleb(-p) for number in ("1.2", "3.5", "-7.123456789")
                  for p in (0, 3, 6, 9, 12, 13, 14, 15, 16, 17, 18, 20, 25)]
        path = self.fixture("signals.csv", "fixed,sci\n" + "".join(f"{n:f},{n:e}\n" for n in values))
        table = reader.read_tables(path)[0]["table"]
        for field in table:
            np.testing.assert_array_equal(table[field], [float(v) for v in values])

    def test_censored_values_reported_with_rows_and_kept(self):
        p = self.fixture("censored.csv", "signal\n1.2\n1.3\n1.2\n1.25\n1.3\n<LOD\ninf\n9999\n")
        data = reader.read_tables(p)[0]["table"]
        report = reader.profile_table(data)["fields"][0]
        self.assertEqual(report["non_numeric_rows"], [6])
        self.assertEqual(report["examples"], ["<LOD"])
        self.assertEqual(report["nonfinite_rows"], [7])
        self.assertEqual(report["max"], 9999)
        self.assertEqual(data["signal"].iloc[5], "<LOD")

    def test_decimal_comma_internal_and_leading_blank(self):
        path = self.fixture("instrument.csv", "\n0,3;1,0\n\n1,1;2,0\n")
        table, info = reader.read_tables(path, delimiter=";", decimal=",")
        self.assertEqual(info["header"], "absent")
        self.assertEqual(info["leading_blank_lines_before_header"], 1)
        np.testing.assert_allclose(table["table"].iloc[:, 0], [0.3, np.nan, 1.1], equal_nan=True)

    def test_duplicate_json_keys_rejected(self):
        p = self.fixture("duplicate.json", '[{"current":0.54,"current":0.83}]')
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            reader.read_tables(p)

    def test_isolate_corrupt_files_and_report_global_encoding(self):
        bad = [self.fixture("blank.npy", ""), self.fixture("blank.mat", ""), self.fixture("records.json", '[{"x":7}]')]
        good = self.fixture("valid.csv", "time,signal\n1,1e308\n2,1e308\n")
        status, report = self.cli(*bad, good, "--json-key", "sample")
        self.assertEqual(status, 1)
        self.assertTrue(all(record["stage"] == "read" and record["error"] for record in report["files"][:3]))
        self.assertEqual(report["files"][3]["tables"]["table"]["fields"][1]["median"], 1e308)
        status, report = self.cli(good, "--encoding", "unknown-codec")
        self.assertEqual((status, report["stage"]), (1, "options"))

    def test_streaming_respects_chunk_boundaries_and_labels(self):
        file = self.fixture("chunks.csv", "run,t,x\n1,1,1\n2,3,2\n3,2,<LOD\n001,4,inf\n4,5,3\n")
        status, report = self.cli(file, "--chunk-size", 2)
        self.assertEqual(status, 0)
        record = report["files"][0]
        self.assertFalse(record["parsing"]["sampled"])
        self.assertIn("run", record["parsing"]["text_columns"])
        profile = record["tables"]["table"]
        self.assertEqual(profile["rows"], 5)
        self.assertEqual(profile["fields"][0]["role"], "text")
        self.assertNotIn("min", profile["fields"][0])
        self.assertIsNone(profile["duplicate_rows_after_first"])
        self.assertFalse(profile["fields"][1]["monotonic_non_decreasing"])
        self.assertEqual(profile["fields"][2]["non_numeric_rows"], [3])
        self.assertEqual(profile["fields"][2]["nonfinite_rows"], [4])
        self.assertNotIn("median", profile["fields"][2])

    def test_hdf5_and_numpy_selected_rows(self):
        values = np.arange(120).reshape((30, 4))
        hdf = self.folder / "synthetic.h5"
        with h5py.File(hdf, "w") as handle:
            handle.create_dataset("run/response", data=values)
        npy = self.folder / "synthetic.npy"
        np.save(npy, values)
        for path in (npy, hdf):
            tables, info = reader.read_tables(path, dataset="run/response", row_start=10, row_count=3)
            np.testing.assert_array_equal(next(iter(tables.values())).to_numpy(), values[10:13])
            self.assertTrue(info["partial"])
            self.assertEqual(info["shape"], [30, 4])

    def test_large_median_and_nested_data_do_not_break_json(self):
        frame = pd.DataFrame({"time": [TIMES[0], TIMES[3]], "signal": [1e308, 1e308],
                              "labels": [{"set": [1]}, {"set": [2]}]})
        result = reader.profile_table(frame)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["fields"][0]["median"], "1700000000000000002.5")
        self.assertEqual(result["fields"][2]["distinct_observed"], 2)


class ScientificIntegrityTests(SyntheticFixture):
    def setUp(self):
        super().setUp()
        self.tables, self.meta = gallery.read_inputs(gallery.DEFAULT_DATA)

    def test_cv_gaps_do_not_sort_or_conflate_nonuniform_sampling(self):
        frame = self.tables["cv"].query("sample == 'Sample A'").copy()
        reduced = frame[~frame.acquisition_index.between(54, 92)]
        protocol = dict(self.meta["cv"], acquisition_step=1)
        with publication_style():
            fig, ax = plt.subplots()
            self.addCleanup(plt.close, fig)
            gallery.plot_cv(ax, reduced, protocol, group_styles(["Sample A"]))
            path = ax.lines[0].get_path()
            self.assertEqual(sum(code == ArtistPath.MOVETO for _, code in path.iter_segments()), 2)
            points = path.vertices[np.isfinite(path.vertices).all(axis=1)]
            np.testing.assert_array_equal(points, reduced[["potential_v", "current_ma"]].values)
            self.assertEqual(len(points), 182)
            with self.assertWarnsRegex(UserWarning, "Nonuniform CV"):
                _, _, cuts = gallery.cv_segments(reduced, {"acquisition_step": None})
            self.assertEqual(cuts, [])
            with self.assertRaisesRegex(ValueError, "acquisition order"):
                gallery.cv_segments(reduced.iloc[::-1], protocol)

    def test_eis_and_captions_share_the_actual_definition(self):
        self.meta["cv"].update(potential_reference="SCE", scan_rate_mv_s=20, acquisition_step=1)
        cv = self.tables["cv"]
        self.tables["cv"] = cv[~((cv["sample"] == "Sample A") & cv.acquisition_index.between(54, 92))]
        frame = self.tables["eis"]
        self.tables["eis"] = frame.assign(minus_im=-frame["z_imag_ohm"])
        self.meta["eis"].update(imaginary_column="minus_im", imaginary_definition="−Im(Z)")
        view = gallery.prepare_eis(self.tables["eis"], self.meta["eis"])
        np.testing.assert_array_equal(view["plotted_minus_z_imag_ohm"], -frame["z_imag_ohm"])
        np.testing.assert_array_equal(view["source_row"], np.arange(1, 71))
        with publication_style():
            fig, ax = plt.subplots()
            self.addCleanup(plt.close, fig)
            gallery.plot_nyquist(ax, self.tables["eis"], self.meta["eis"], group_styles(["Sample A", "Sample B"]),
                                  prepared=view)
            gallery.verify_eis(ax, view)
            ax.lines[0].set_ydata(-ax.lines[0].get_ydata())
            with self.assertRaises(AssertionError):
                gallery.verify_eis(ax, view)
        summary = gallery.measurement_summary(self.tables, self.meta, view, {})
        self.assertEqual(summary["cv"][0]["break_before"], [93])
        text = gallery.captions(summary)
        for part in ("SCE", "20 mV", "182/182", "221/221", "minus_im", "used as supplied"):
            self.assertIn(part, text)
        self.assertNotIn("Ag/AgCl", text)
        self.meta["cv"].pop("potential_reference")
        self.assertIn("reference unknown", gallery.captions(gallery.measurement_summary(self.tables, self.meta, view, {})))

    def test_unknown_impedance_unit_does_not_create_a_label(self):
        with self.assertRaisesRegex(ValueError, "impedance"):
            gallery.prepare_eis(self.tables["eis"], dict(self.meta["eis"], impedance_unit="unknown"))


if __name__ == "__main__":
    unittest.main()
