import json
import errno
import shutil
import subprocess
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills" if (ROOT / "skills/scientific-plotting").is_dir() else ROOT) / "scientific-plotting"
sys.path[:0] = [str(ROOT / "examples"), str(SKILL / "scripts")]

import generate_figures as example
import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from export_figure import export_figure
from inspect_data import profile_table, read_tables, sha256_file
from plot_utils import figure_size, group_styles, publication_style
from validate_figure import audit_figure, validate_exports


@contextmanager
def scratch():
    # Inherited parent ACLs keep the scratch directory writable in Windows sandboxes.
    parent = (ROOT / ".test-scratch").resolve()
    parent.mkdir(exist_ok=True)
    path = parent / uuid4().hex
    path.mkdir()
    try:
        yield path
    finally:
        if path.resolve().parent == parent and path.is_relative_to(ROOT):
            shutil.rmtree(path)


class ReaderTests(unittest.TestCase):
    def test_text_encoding_and_acquisition_gap(self):
        with scratch() as folder:
            path = folder / "instrument.dat"
            path.write_text("Instrument preamble\n\nV;I\n0;2\n1;3\n\n0;5\n", encoding="utf-16")
            digest = sha256_file(path)
            tables, info = read_tables(path, delimiter=";", skiprows=1)
            frame = tables["table"]
            np.testing.assert_allclose(frame["V"], [0, 1, np.nan, 0], equal_nan=True)
            self.assertEqual(info["encoding"], "utf-16")
            self.assertEqual(info["leading_blank_lines_before_header"], 1)
            self.assertEqual(sha256_file(path), digest)

    def test_headerless_and_ragged_table(self):
        with scratch() as folder:
            path = folder / "values.txt"
            path.write_text("3 4\n5 6\n3 7\n", encoding="utf-8")
            tables, info = read_tables(path)
            self.assertEqual(info["header"], "absent")
            np.testing.assert_array_equal(tables["table"]["column_1"], [3, 5, 3])
            path.write_text("x,y\n0,5,27\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Ragged record"):
                read_tables(path, delimiter=",")

    def test_profile_flags_without_filtering(self):
        with scratch() as folder:
            path = folder / "records.csv"
            path.write_text("sample,value\nNA,1\nA,2\nA,2\nB,3\nC,100\nD,\n", encoding="utf-8")
            table = read_tables(path)[0]["table"]
            profile = profile_table(table)
            self.assertEqual(len(table), 6)
            self.assertEqual(table["sample"].iloc[0], "NA")
            self.assertEqual(profile["duplicate_rows_after_first"], 1)
            self.assertEqual(profile["fields"][1]["missing"], 1)
            self.assertEqual(profile["fields"][1]["iqr_1_5_candidates"], 1)
            self.assertEqual(profile["fields"][1]["max"], 100)

    def test_excel_multiple_sheets(self):
        with scratch() as folder:
            path = folder / "workbook.xlsx"
            with pd.ExcelWriter(path, engine="openpyxl") as book:
                pd.DataFrame({"a": [3, 2]}).to_excel(book, sheet_name="raw", index=False)
                pd.DataFrame({"b": [4]}).to_excel(book, sheet_name="second", index=False)
            tables, info = read_tables(path)
            self.assertEqual(info["sheets"], ["raw", "second"])
            np.testing.assert_array_equal(tables["raw"]["a"], [3, 2])
            self.assertEqual(list(read_tables(path, sheet="second")[0]), ["second"])

    def test_json_and_xml_records(self):
        with scratch() as folder:
            json_file = folder / "records.json"
            json_file.write_text(json.dumps({"observations": [{"x": 3}, {"x": 1}]}), encoding="utf-8")
            np.testing.assert_array_equal(read_tables(json_file, json_key="observations")[0]["observations"]["x"], [3, 1])
            xml_file = folder / "records.xml"
            xml_file.write_text("<root><row><x>3</x></row><row><x>1</x></row></root>", encoding="utf-8")
            np.testing.assert_array_equal(read_tables(xml_file, xml_row_tag="row")[0]["row"]["x"], ["3", "1"])

    def test_numpy_no_pickle_and_numeric_array(self):
        with scratch() as folder:
            path = folder / "array.npy"
            np.save(path, [[3, 2], [1, 0]])
            np.testing.assert_array_equal(read_tables(path)[0]["array"].to_numpy(), [[3, 2], [1, 0]])
            np.save(path, np.array([{"a": 1}], dtype=object))
            with self.assertRaisesRegex(ValueError, "allow_pickle=False"):
                read_tables(path)

    def test_hdf5_and_mat_dataset_selection(self):
        import h5py
        from scipy.io import savemat

        with scratch() as folder:
            values = np.array([[3, 2], [1, 0]])
            hdf = folder / "test.h5"
            mat = folder / "test.mat"
            with h5py.File(hdf, "w") as handle:
                handle.create_dataset("run/values", data=values)
            savemat(mat, {"values": values})
            for file, dataset in [(hdf, "run/values"), (mat, "values")]:
                self.assertIn(dataset, [item["name"] for item in read_tables(file)[1]["available_datasets"]])
                np.testing.assert_array_equal(read_tables(file, dataset=dataset)[0][dataset].to_numpy(), values)


class StyleAndExportTests(unittest.TestCase):
    def test_presets_and_native_fallback(self):
        previous = mpl.rcParams["axes.labelsize"]
        with publication_style("origin", use_scienceplots=False) as applied:
            self.assertFalse(applied)
            self.assertEqual(mpl.rcParams["axes.labelsize"], 9)
            self.assertEqual(mpl.rcParams["xtick.direction"], "in")
            self.assertFalse(mpl.rcParams["text.usetex"])
            self.assertEqual(mpl.rcParams["pdf.fonttype"], 42)
            self.assertEqual(mpl.rcParams["svg.fonttype"], "none")
            self.assertEqual(mpl.colors.to_hex(mpl.rcParams["figure.facecolor"]), "#ffffff")
        with publication_style("nature", style_override={"axes.labelsize": 6.5}):
            self.assertEqual(mpl.rcParams["axes.labelsize"], 6.5)
            self.assertAlmostEqual(figure_size("double", preset="nature")[0] * 25.4, 183)
        self.assertEqual(mpl.rcParams["axes.labelsize"], previous)
        self.assertEqual(group_styles(["A", "A", "B"]), group_styles(["A", "B"]))

    def test_exports_checks_and_protection(self):
        with scratch() as folder, publication_style():
            spec = figure_size(height_mm=63)
            fig, ax = plt.subplots(figsize=spec, layout="constrained")
            try:
                ax.plot([0, 1], [0, 1])
                ax.set(xlabel="Time (s)", ylabel="Potential (V)")
                self.assertEqual(audit_figure(fig)["warnings"], [])
                outputs = export_figure(fig, folder / "curve", formats=("png", "pdf", "svg", "tiff"))
                checks = validate_exports(outputs.values(), dpi=600, width_mm=89, height_mm=63, require_text=True)
                self.assertEqual([item["errors"] for item in checks], [[], [], [], []])
                self.assertEqual(checks[1]["font_subtypes"], ["/Type0"])
                self.assertGreater(checks[2]["text_elements"], 0)
                self.assertTrue(validate_exports([outputs["png"]], width_mm=77)[0]["errors"])
                digest = sha256_file(outputs["png"])
                with self.assertRaises(FileExistsError):
                    export_figure(fig, folder / "curve")
                with self.assertRaisesRegex(ValueError, "input file"):
                    export_figure(fig, folder / "curve", overwrite=True, protected_sources=[outputs["png"]])
                self.assertEqual(sha256_file(outputs["png"]), digest)
                self.assertFalse(list(folder.glob(".figure-*")))
            finally:
                plt.close(fig)

    def test_export_on_a_filesystem_without_hard_links(self):
        with scratch() as folder, publication_style():
            fig, ax = plt.subplots()
            try:
                ax.plot([1, 2], [2, 4])
                unsupported = OSError(errno.ENOTSUP, "No hard-link support")
                with patch.object(Path, "hardlink_to", side_effect=unsupported):
                    files = export_figure(fig, folder / "curve", formats=("png",), dpi=100)
                self.assertEqual(validate_exports(files.values(), dpi=100)[0]["errors"], [])
                self.assertFalse(list(folder.glob(".figure-*")))
            finally:
                plt.close(fig)

    def test_standalone_commands_from_another_working_directory(self):
        skill = SKILL.resolve()
        scripts = skill / "scripts"
        data = skill / "examples" / "synthetic_time_series.csv"
        builder = skill / "examples" / "build_time_series.py"
        with scratch() as folder:
            def run(script, *arguments):
                return subprocess.check_output([sys.executable, str(scripts / script), *map(str, arguments)],
                                               cwd=folder, text=True, encoding="utf-8")

            before = sha256_file(data)
            profile = json.loads(run("inspect_data.py", data))
            self.assertEqual(profile["files"][0]["tables"]["table"]["rows"], 6)
            styles = json.loads(run("plot_utils.py", "--preset", "nature", "--column", "double"))
            self.assertAlmostEqual(styles["size_inches"][0] * 25.4, 183)
            run("export_figure.py", builder, "time", "--protect", data)
            checks = json.loads(run("validate_figure.py", "time.png", "time.pdf", "time.svg", "--require-text",
                                    "--width-mm", 89, "--height-mm", 65, "--dpi", 600))
            self.assertEqual([entry["errors"] for entry in checks], [[], [], []])
            self.assertEqual(sha256_file(data), before)


class ScientificFigureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables, cls.metadata = example.read_inputs(example.DEFAULT_DATA)
        with publication_style():
            cls.figures = dict((name, (fig, offsets)) for name, fig, offsets in example.build_figures(cls.tables, cls.metadata, preset="origin"))
            cls.audits = {name: audit_figure(fig) for name, (fig, _) in cls.figures.items()}

    @classmethod
    def tearDownClass(cls):
        for fig, _ in cls.figures.values():
            plt.close(fig)

    def test_cv_plot_preserves_original_scan_in_both_directions(self):
        ax = self.figures["cv"][0].axes[0]
        self.assertEqual(ax.get_xlabel(), "Potential (V vs Ag/AgCl)")
        groups = self.tables["cv"].groupby("sample", sort=False)
        for line, (_, frame) in zip(ax.lines, groups):
            np.testing.assert_array_equal(line.get_xdata(), frame["potential_v"])
            np.testing.assert_array_equal(line.get_ydata(), frame["current_ma"])
            steps = np.diff(line.get_xdata())
            self.assertTrue((steps > 0).any() and (steps < 0).any())

    def test_nyquist_sign_cases_and_identical_axis_scale(self):
        frame = self.tables["eis"]
        imaginary = frame["z_imag_ohm"]
        direct = example.nyquist_ordinate(frame, "z_imag_ohm", "Im(Z)")
        np.testing.assert_array_equal(direct, -imaginary)
        negated = frame.assign(minus_z=-imaginary)
        np.testing.assert_array_equal(example.nyquist_ordinate(negated, "minus_z", "−Im(Z)"), direct)
        with self.assertRaisesRegex(ValueError, "definition is required"):
            example.nyquist_ordinate(frame, "z_imag_ohm", "unknown")
        ax = self.figures["nyquist"][0].axes[0]
        self.assertEqual(ax.get_ylabel(), "−Z″ (Ω)")
        np.testing.assert_array_equal(ax.lines[0].get_ydata(), direct.loc[frame["sample"] == "Sample A"])
        self.assertLess(direct.min(), 0)
        origin, dx, dy = ax.transData.transform([(0, 0), (1, 0), (0, 1)])
        self.assertAlmostEqual(np.linalg.norm(dx - origin), np.linalg.norm(dy - origin), places=6)

    def test_group_plot_preserves_replicates_and_reported_medians(self):
        ax = self.figures["groups"][0].axes[0]
        groups = self.tables["groups"].groupby("sample", sort=False)
        self.assertEqual(len(ax.lines), 3)
        for line, dash, (_, group) in zip(ax.lines, ax.collections, groups):
            np.testing.assert_array_equal(line.get_ydata(), group["response_ma"])
            np.testing.assert_allclose(dash.get_segments()[0][:, 1], group["response_ma"].median())

    def test_screening_preserves_missing_cell(self):
        ax = self.figures["screening"][0].axes[0]
        grid = example.screening_grid(self.tables["screening"])
        mask = np.ma.getmaskarray(ax.collections[0].get_array()).reshape(grid.shape)
        self.assertEqual(int(mask.sum()), 1)
        self.assertTrue(mask[grid.index.get_loc(0.2), grid.columns.get_loc(70)])
        self.assertEqual(ax.texts[0].get_position(), (70, 0.2))

    def test_ternary_has_all_points_and_rejects_bad_closure(self):
        frame = self.tables["ternary"]
        ax = self.figures["ternary"][0].axes[0]
        self.assertEqual(ax.name, "ternary")
        self.assertEqual(len(ax.collections[0].get_offsets()), len(frame))
        np.testing.assert_allclose(example.validated_composition(frame, 1).sum(axis=0), 1)
        fractional = frame.assign(component_a=frame["component_a"] + 0.08)
        with self.assertRaisesRegex(ValueError, "closed"):
            example.validated_composition(fractional, 1)

    def test_raman_display_offset_preserves_peak_x_and_series_values(self):
        fig, offsets = self.figures["raman"]
        for line, (name, frame) in zip(fig.axes[0].lines, self.tables["raman"].groupby("sample", sort=False)):
            np.testing.assert_array_equal(line.get_xdata(), frame["shift_cm_inverse"])
            np.testing.assert_allclose(line.get_ydata() - offsets[name], frame["intensity_au"], rtol=0, atol=1e-14)

    def test_all_presets_keep_eis_scale_and_can_render_ternary(self):
        for preset in ("origin", "minimal", "nature"):
            with self.subTest(preset=preset), publication_style(preset):
                for name, fig, _ in example.build_figures(self.tables, self.metadata, preset=preset):
                    try:
                        if name not in {"nyquist", "multipanel", "ternary"}:
                            continue
                        self.assertEqual(audit_figure(fig)["warnings"], [])
                        if name == "ternary":
                            self.assertEqual(fig.axes[0].collections[0].get_cmap().name, mpl.rcParams["image.cmap"])
                            continue
                        ax = fig.axes[1 if name == "multipanel" else 0]
                        origin, dx, dy = ax.transData.transform([(0, 0), (1, 0), (0, 1)])
                        self.assertAlmostEqual(np.linalg.norm(dx - origin), np.linalg.norm(dy - origin), places=6)
                        for line in ax.lines[:2]:
                            for coord, limits in [(line.get_xdata(), ax.get_xlim()), (line.get_ydata(), ax.get_ylim())]:
                                self.assertLess(limits[0], np.min(coord))
                                self.assertGreater(limits[1], np.max(coord))
                    finally:
                        plt.close(fig)

    def test_style_override_changes_colormap_without_imputing_missing_cell(self):
        with publication_style(style_override={"image.cmap": "magma"}):
            fig, ax = plt.subplots()
            try:
                example.plot_screening(ax, self.tables["screening"])
                self.assertEqual(ax.collections[0].get_cmap().name, "magma")
                self.assertEqual(np.ma.getmaskarray(ax.collections[0].get_array()).sum(), 1)
            finally:
                plt.close(fig)

    def test_panel_lettering_colors_and_bounds(self):
        axes = self.figures["multipanel"][0].axes[:4]
        self.assertEqual([ax.get_title(loc="left") for ax in axes], list("abcd"))
        self.assertEqual(axes[0].lines[0].get_color(), axes[1].lines[0].get_color())
        for name, audit in self.audits.items():
            self.assertEqual(audit["warnings"], [], name)


if __name__ == "__main__":
    unittest.main()
