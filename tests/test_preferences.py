"""Portable regression cases for style overrides, exports and reader fidelity."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from uuid import uuid4

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from cycler import cycler
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills" if (ROOT / "skills/scientific-plotting").is_dir() else ROOT) / "scientific-plotting"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

from export_figure import export_figure
from inspect_data import read_tables, sha256_file
from plot_utils import figure_size, group_styles, panel_letters, publication_style
from validate_figure import audit_figure, validate_exports


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / ".test-scratch" / uuid4().hex
        self.folder.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.folder)

    def new_plot(self, **kwargs):
        fig, ax = plt.subplots(**kwargs)
        self.addCleanup(plt.close, fig)
        return fig, ax

    def test_user_cycle_and_per_sample_precedence(self):
        cycle = cycler(color=["teal", "purple"], marker=["v", "p"], linestyle=[":", "-"])
        with publication_style(style_override={"axes.prop_cycle": cycle}):
            _, ax = self.new_plot()
            line, = ax.plot([1, 2], [3, 4])
            mapping = group_styles(["A", "B", "A"], overrides={"B": {"marker": "X"}})
            self.assertEqual(mapping["A"], {"color": line.get_color(), "marker": line.get_marker(),
                                            "linestyle": line.get_linestyle()})
            self.assertEqual(mapping["B"], {"color": "purple", "marker": "X", "linestyle": "-"})
        with publication_style(style_override={"axes.prop_cycle": cycle}, colors=["navy", "red", "olive"]):
            third = group_styles(["A", "B", "C"])["C"]
            self.assertEqual(third, {"color": "olive", "marker": "v", "linestyle": ":"})

    def test_nested_scopes_restore_even_on_errors(self):
        start = mpl.rcParams["axes.prop_cycle"]
        with publication_style("nature", colors="maroon"):
            self.assertAlmostEqual(figure_size("double")[0] * 25.4, 183)
            with self.assertRaises(ValueError):
                with publication_style("minimal", colors=["navy"]):
                    self.assertEqual(group_styles(["A"])["A"]["color"], "navy")
                    self.assertFalse(mpl.rcParams["axes.spines.top"])
                    figure_size(width_mm=0)
            self.assertEqual(group_styles(["A"])["A"]["color"], "maroon")
            self.assertTrue(mpl.rcParams["axes.spines.top"])
        self.assertEqual(mpl.rcParams["axes.prop_cycle"], start)

    def test_file_and_explicit_preferences_survive_export(self):
        style = self.folder / "project.mplstyle"
        style.write_text("figure.figsize: 4, 2\nfigure.facecolor: F4EAE1\nsavefig.dpi: 220\n"
                         "savefig.transparent: true\nlines.linewidth: 2.3\n", encoding="utf-8")
        with publication_style(style_override=style):
            self.assertEqual(figure_size(), (4, 2))
            fig, ax = self.new_plot(figsize=figure_size())
            line, = ax.plot([0, 1], [1, 2])
            self.assertEqual(line.get_linewidth(), 2.3)
            for name, dpi, rgba, params in [
                ("clear", 220, None, {}),
                ("tinted", 180, (244, 234, 225, 255), {"dpi": 180, "transparent": False}),
            ]:
                path = export_figure(fig, self.folder / name, formats="png", **params)["png"]
                self.assertFalse(validate_exports([path], dpi=dpi, width_mm=101.6, height_mm=50.8)[0]["errors"])
                with Image.open(path) as im:
                    if rgba is None:
                        self.assertEqual(im.getpixel((0, 0))[-1], 0)
                    else:
                        self.assertEqual(im.getpixel((0, 0)), rgba)

    def test_figure_dpi_and_one_pixel_rounding(self):
        with publication_style(style_override={"savefig.dpi": "figure"}):
            fig, ax = self.new_plot(figsize=figure_size(width_mm=88.8, height_mm=62.9), dpi=96)
            ax.plot([0, 1], [2, 3])
            path = export_figure(fig, self.folder / "screen", formats="png")["png"]
            self.assertFalse(validate_exports([path], dpi=96, width_mm=88.8, height_mm=62.9)[0]["errors"])
            self.assertTrue(validate_exports([path], width_mm=80)[0]["errors"])

    def test_export_from_importable_scripts_package(self):
        code = """import sys
sys.path.insert(0, sys.argv[1])
from scripts.plot_utils import publication_style
from scripts.export_figure import export_figure
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
with publication_style(style_override={"savefig.dpi": "figure"}):
    fig, ax = plt.subplots(dpi=150)
    ax.plot([0, 1], [1, 2])
    export_figure(fig, "synthetic", formats="png")
"""
        subprocess.run([sys.executable, "-c", code, str(SKILL)], cwd=self.folder, check=True)
        self.assertFalse(validate_exports([self.folder / "synthetic.png"], dpi=150)[0]["errors"])

    def test_cli_sizes_colors_and_transparency(self):
        builder = SKILL / "examples/build_time_series.py"
        cli = [sys.executable, str(SCRIPTS / "export_figure.py"), str(builder), "custom",
               "--preset", "minimal", "--colors", "#703359", "teal", "--width-mm", "104",
               "--height-mm", "62", "--transparent", "--dpi", "300"]
        subprocess.run(cli, cwd=self.folder, check=True, capture_output=True)
        paths = [self.folder / ("custom." + ext) for ext in ("png", "svg", "pdf")]
        results = validate_exports(paths, width_mm=104, height_mm=62, dpi=300, require_text=True)
        self.assertEqual([row["errors"] for row in results], [[], [], []])
        self.assertIn("#703359", paths[1].read_text(encoding="utf-8").lower())
        with Image.open(paths[0]) as im:
            self.assertEqual(im.getpixel((0, 0))[-1], 0)

    def test_bad_styles_do_not_leave_partial_changes(self):
        old = mpl.rcParams["axes.linewidth"]
        with self.assertRaises(ValueError):
            with publication_style(colors=["not_a_color"]):
                self.fail("Invalid color was accepted")
        with self.assertRaises(FileNotFoundError):
            with publication_style(style_override=self.folder / "missing.mplstyle"):
                self.fail("Missing style was ignored")
        self.assertEqual(old, mpl.rcParams["axes.linewidth"])

    def test_panel_font_and_location(self):
        with publication_style("nature"):
            _, ax = self.new_plot()
            label, = panel_letters([ax], loc="right", fontweight="normal")
            self.assertEqual(ax.get_title(loc="right"), "a")
            self.assertEqual(label.get_fontweight(), "normal")
            self.assertEqual(label.get_fontsize(), 7)
            custom, = panel_letters([ax], size=9, weight="light")
            self.assertEqual(custom.get_fontsize(), 9)
            self.assertEqual(custom.get_fontweight(), "light")

    def test_layout_flags_dense_labels_and_off_page_note(self):
        with publication_style():
            fig, ax = self.new_plot(figsize=(3, 2))
            ax.set(xlabel="Group", ylabel="Value")
            ax.set_xticks([0.45, 0.5, 0.55], ["Condition A", "Condition B", "Condition C"])
            fig.text(1.2, 0.5, "outside")
            original = fig.canvas
            issues = audit_figure(fig)["warnings"]
            self.assertTrue(any("overlapping x" in issue for issue in issues))
            self.assertTrue(any("figure Text" in issue for issue in issues))
            self.assertIs(fig.canvas, original)

    def test_shared_axis_needs_only_one_label(self):
        with publication_style():
            fig, axes = self.new_plot(nrows=2, sharex=True)
            self.assertTrue(any("missing x" in s for s in audit_figure(fig)["warnings"]))
            axes[-1].set_xlabel("Time (s)")
            self.assertFalse(any("missing x" in s for s in audit_figure(fig)["warnings"]))

    def test_excel_no_header_keeps_first_record_and_skiprows(self):
        path = self.folder / "synthetic.xlsx"
        with pd.ExcelWriter(path) as workbook:
            pd.DataFrame([["run", None], [5, 9], [6, 10]]).to_excel(workbook, sheet_name="scan", index=False, header=False)
            pd.DataFrame([["run", None], ["sample", "value"], ["NA", 3]]).to_excel(
                workbook, sheet_name="groups", index=False, header=False)
        before = sha256_file(path)
        tables, info = read_tables(path, skiprows=1)
        self.assertEqual(info["headers"], {"scan": "absent", "groups": "present"})
        self.assertEqual(tables["scan"].values.tolist(), [[5, 9], [6, 10]])
        self.assertEqual(tables["groups"]["sample"].tolist(), ["NA"])
        raw, _ = read_tables(path, sheet="groups", header="absent", skiprows=1)
        self.assertEqual(raw["groups"].iloc[0].tolist(), ["sample", "value"])
        self.assertEqual(sha256_file(path), before)

    def test_one_corrupt_file_does_not_hide_valid_profile(self):
        broken = self.folder / "synthetic.xlsx"
        broken.write_bytes(b"invalid workbook")
        valid = SKILL / "examples/synthetic_time_series.csv"
        run = subprocess.run([sys.executable, str(SCRIPTS / "inspect_data.py"), str(broken), str(valid)],
                             cwd=self.folder, text=True, capture_output=True)
        self.assertEqual(run.returncode, 1)
        bad, good = json.loads(run.stdout)["files"]
        self.assertIn("error", bad)
        self.assertEqual(good["tables"]["table"]["rows"], 6)

    def test_nan_validation_targets_rejected(self):
        with self.assertRaises(ValueError):
            validate_exports([], width_mm=float("nan"))


if __name__ == "__main__":
    unittest.main()
