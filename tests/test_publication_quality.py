"""Synthetic checks for visible content, scoped preferences and transactional exports."""

import hashlib
import json
import shutil
import subprocess
import sys
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills" if (ROOT / "skills/scientific-plotting").is_dir() else ROOT) / "scientific-plotting"
sys.path.insert(0, str(SKILL / "scripts"))

import export_figure as exporter
from plot_utils import active_preferences, figure_size, group_styles, panel_letters, publication_style
from preferences import available_cjk_font, read_preferences, resolved_fonts
from validate_figure import audit_figure, improve_layout, validate_exports


class PublicationQualityTests(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / ".test-scratch" / uuid4().hex
        self.folder.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.folder)
        self.addCleanup(plt.close, "all")

    def plot(self):
        fig, ax = plt.subplots(figsize=figure_size(), layout="constrained")
        ax.plot([0, 1, 2, 3], [0.1, 0.4, 0.35, 0.8], "o-", label="A")
        ax.set(xlabel="Time (s)", ylabel="Response (mA)")
        return fig, ax

    def test_project_settings_respect_current_request_and_reset(self):
        config = SKILL / "examples/project-preferences.json"
        with publication_style("minimal", preferences=config, colors=["black", "brown"],
                               style_override={"axes.labelsize": 8}):
            self.assertEqual(active_preferences()["preset"], "minimal")
            self.assertEqual(mpl.rcParams["axes.labelsize"], 8)
            self.assertAlmostEqual(figure_size()[1] * 25.4, 68)
            self.assertAlmostEqual(figure_size(width_mm=99)[0] * 25.4, 99)
            groups = group_styles(["Sample A", "Sample B", "other"], overrides={"Sample B": {"color": "red"}})
            self.assertEqual(groups["Sample A"]["color"], "#1769A6")
            self.assertEqual(groups["Sample B"]["color"], "red")
            self.assertEqual(groups["other"]["color"], "black")
        self.assertEqual(active_preferences(), {})

    def test_only_appearance_settings_in_project_json(self):
        for p in ({"rc": {"text.usetex": True}}, {"dpi": -3}, {"foo": True}, {"groups": {"A": {"data": 1}}},
                  {"column": "single", "width_mm": 78}, {"formats": ["bad"]}, {"colors": ["badcolor"]}):
            with self.subTest(p=p), self.assertRaises(ValueError):
                read_preferences(p)
        path = self.folder / "settings.json"
        path.write_text('{"dpi": 100, "dpi": 120}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate preference"):
            read_preferences(path)

    def test_active_file_lookup_and_cli_overrides(self):
        def run(*args):
            return subprocess.run([sys.executable, str(SKILL / "scripts/plot_utils.py"), *args],
                                  cwd=self.folder, capture_output=True, text=True, encoding="utf-8")
        config = self.folder / "scientific-plotting.json"
        self.assertEqual(run("--init-preferences", str(config)).returncode, 0)
        self.assertNotEqual(run("--init-preferences", str(config)).returncode, 0)
        report = json.loads(run("--preset", "nature", "--width-mm", "102").stdout)
        self.assertEqual(report["preset"], "nature")
        self.assertAlmostEqual(report["size_inches"][0] * 25.4, 102)
        self.assertAlmostEqual(report["size_inches"][1] * 25.4, 68)
        self.assertAlmostEqual(json.loads(run("--no-preferences").stdout)["size_inches"][1] * 25.4, 65)

    def test_file_and_module_use_one_context(self):
        style = self.folder / "synthetic.mplstyle"
        style.write_text("figure.dpi: 120\nsavefig.dpi: figure\n", encoding="utf-8")
        for i, invocation in enumerate((["scripts/export_figure.py"], ["-m", "scripts.export_figure"])):
            out = self.folder / f"synthetic_{i}"
            cmd = [sys.executable, *invocation, "examples/build_time_series.py", str(out), "--preset", "nature",
                   "--format", "png", "--style-override", str(style), "--column", "double", "--report", "--strict"]
            subprocess.run(cmd, cwd=SKILL, capture_output=True, check=True)
            self.assertFalse(validate_exports([out.with_suffix(".png")], width_mm=183, dpi=120)[0]["errors"])
            self.assertEqual(json.loads(out.with_suffix(".plot.json").read_text("utf-8"))["dpi"], 120)

    def test_distinct_scatter_markers_and_explicit_choices(self):
        with publication_style():
            styles = group_styles(list("ABCDEFGH"))
            self.assertEqual(len({(s["color"], s["marker"]) for s in styles.values()}), 8)
            with self.assertWarnsRegex(UserWarning, "Repeated"):
                styles = group_styles(["A", "B"], overrides={"B": {"color": "#1769A6", "marker": "o"}})
            self.assertEqual(styles["B"]["marker"], "o")

    def test_grayscale_conflicts_and_directly_labeled_facets(self):
        from plot_utils import facet_axes, grayscale_conflicts
        same = {"A": {"color": "#777777", "marker": "o"}, "B": {"color": "#787878", "marker": "o"}}
        self.assertEqual(grayscale_conflicts(same), [("A", "B")])
        same["B"]["marker"] = "s"
        self.assertEqual(grayscale_conflicts(same), [])
        with publication_style():
            labels = list("ABCDEFGH")
            fig, axes = facet_axes(labels)
            self.assertEqual(len(fig.axes), 8)
            self.assertEqual(list(axes), labels)
            for name, ax in axes.items():
                ax.plot([1, 2], [0, 1])
                self.assertEqual(ax.get_title(), name)
            fig.supxlabel("Time (s)")
            fig.supylabel("Response (mA)")
            self.assertFalse(audit_figure(fig)["warnings"])

    def test_left_title_is_preserved(self):
        with publication_style():
            fig, ax = self.plot()
            title = ax.set_title("Condition A", loc="left")
            label, = panel_letters([ax])
            audit_figure(fig)
            self.assertEqual(ax.get_title(loc="left"), "Condition A")
            self.assertEqual(label.get_text(), "a")
            fig.canvas.draw()
            self.assertFalse(label.get_window_extent().overlaps(title.get_window_extent()))

    def test_cjk_font_if_present_or_structured_warning(self):
        with publication_style():
            fig, ax = self.plot()
            ax.set(xlabel="时间 (s)", ylabel="电流 (mA)")
            audit = audit_figure(fig)
            if available_cjk_font():
                self.assertIn(available_cjk_font(), resolved_fonts())
                self.assertEqual(audit["missing_glyphs"], [])
                exporter.export_figure(fig, self.folder / "synthetic_chinese", strict=True, dpi=120)
                text = PdfReader(self.folder / "synthetic_chinese.pdf").pages[0].extract_text()
                self.assertIn("时间", text.replace("\n", "").replace(" ", ""))
            else:
                self.assertTrue(audit["missing_glyphs"])
        with publication_style(style_override={"font.family": ["DejaVu Sans"]}, font_fallback=False):
            fig, ax = self.plot()
            ax.set_xlabel("时间")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.assertTrue(audit_figure(fig)["missing_glyphs"])
                with self.assertRaisesRegex(ValueError, "Glyph"):
                    exporter.export_figure(fig, self.folder / "synthetic_bad", strict=True)
            self.assertFalse((self.folder / "synthetic_bad.png").exists())

    def test_blank_raster_and_empty_svg(self):
        png = self.folder / "synthetic_blank.png"
        Image.new("RGBA", (100, 200), "white").save(png, dpi=(100, 100))
        self.assertTrue(validate_exports([png])[0]["errors"])
        svg = self.folder / "synthetic_text.svg"
        for content, valid in (("<text> </text>", False), ("<g display='none'><text>hidden</text></g>", False),
                               ("<text><tspan>Axis label</tspan></text>", True)):
            svg.write_text(f"<svg xmlns='http://www.w3.org/2000/svg' width='89mm' height='65mm'>{content}</svg>",
                           encoding="utf-8")
            self.assertEqual(not validate_exports([svg], require_text=True)[0]["errors"], valid)

    def test_cropbox_changes_visible_dimensions_with_rotation(self):
        pdf = self.folder / "synthetic_cropped.pdf"
        writer = PdfWriter()
        page = writer.add_blank_page(width=89 * 72 / 25.4, height=65 * 72 / 25.4)
        page.cropbox.upper_right = (44.5 * 72 / 25.4, 65 * 72 / 25.4)
        writer.write(pdf)
        report = validate_exports([pdf], width_mm=89)[0]
        self.assertTrue(report["errors"])
        self.assertTrue(report["cropped"])
        self.assertAlmostEqual(report["size_mm"][0], 44.5, places=4)
        page.rotate(90)
        writer.write(pdf)
        self.assertFalse(validate_exports([pdf], width_mm=65, height_mm=44.5)[0]["errors"])

    def test_outside_points_and_best_legend(self):
        with publication_style():
            fig, ax = self.plot()
            ax.set_xlim(0, 1.5)
            report = audit_figure(fig)
            self.assertEqual(report["axes"][0]["outside_vertices"], 2)
            self.assertTrue(any("outside current limits" in line for line in report["warnings"]))
            fig, ax = plt.subplots(figsize=(4, 3), layout="constrained")
            ax.plot([0, 1], [0, 1], label="Observed")
            ax.set(xlabel="X", ylabel="Y")
            ax.legend(loc="center")
            self.assertTrue(audit_figure(fig)["axes"][0]["legend_covers_data"])
            update = improve_layout(fig)
            self.assertTrue(update["changes"])
            self.assertFalse(update["after"]["axes"][0]["legend_covers_data"])

    def test_revert_each_failed_replacement(self):
        with publication_style():
            fig, ax = self.plot()
            base = self.folder / "synthetic"
            files = exporter.export_figure(fig, base, dpi=110, report=True)
            report = base.with_suffix(".plot.json")
            before = {p: p.read_bytes() for p in [*files.values(), report]}
            ax.lines[0].set_color("purple")
            replace = Path.replace
            for target in before:
                def fail(source, destination):
                    if destination == target:
                        raise PermissionError("Synthetic file lock")
                    return replace(source, destination)
                with self.subTest(target=target.name), patch.object(Path, "replace", fail):
                    with self.assertRaises(PermissionError):
                        exporter.export_figure(fig, base, dpi=110, overwrite=True, report=True)
                    self.assertTrue(all(p.read_bytes() == prior for p, prior in before.items()))
                    self.assertEqual(list(self.folder.glob(".figure-*")), [])

    def test_publish_failure_removes_only_new_files(self):
        with publication_style():
            fig, ax = self.plot()
            base = self.folder / "synthetic"
            publish = exporter._publish_new
            def interrupted(source, target):
                if target.suffix == ".pdf":
                    raise FileExistsError(target)
                publish(source, target)
            with patch.object(exporter, "_publish_new", interrupted):
                with self.assertRaises(FileExistsError):
                    exporter.export_figure(fig, base, dpi=100)
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_report_and_transparent_copy_preserve_input(self):
        with publication_style(preferences={"also_transparent_png": True, "formats": ["png"], "dpi": 135}):
            fig, _ = self.plot()
            base = self.folder / "synthetic"
            source = SKILL / "examples/synthetic_time_series.csv"
            files = exporter.export_figure(fig, base, protected_sources=[source], report=True, strict=True)
            self.assertEqual(list(files), ["png", "transparent_png"])
            report = json.loads(base.with_suffix(".plot.json").read_text("utf-8"))
            self.assertEqual(report["protected_inputs"][0]["sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
            self.assertEqual(len(report["files"]), 2)
            for entry in report["files"]:
                p = self.folder / entry["file"]
                self.assertEqual(entry["sha256"], hashlib.sha256(p.read_bytes()).hexdigest())
                with Image.open(p) as im:
                    self.assertEqual(im.getpixel((0, 0))[-1], 0 if entry["transparent"] else 255)


if __name__ == "__main__":
    unittest.main()
