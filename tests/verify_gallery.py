"""Validate the full synthetic gallery and replay its self-contained builder with original inputs."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills" if (ROOT / "skills/scientific-plotting").is_dir() else ROOT) / "scientific-plotting"
INPUT = ROOT / "docs/gallery/data" if (ROOT / "docs/gallery/data").is_dir() else ROOT / "examples/synthetic"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
from validate_figure import validate_exports


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def ensure(condition, what):
    if not condition:
        raise ValueError(what)


def check(output):
    output = Path(output).resolve()
    manifest = json.loads((output / "sha256.json").read_text("utf-8"))
    ensure(len(manifest) == 63, "Expected 63 regular gallery files")
    raw = {p.name: digest(p) for p in INPUT.glob("synthetic_*")}
    ensure(len(raw) == 7, "Expected seven source files (six CSVs and metadata)")
    for preset in ("origin", "minimal", "nature"):
        folder = output / preset
        record = json.loads((folder / "plot_metadata.json").read_text("utf-8"))
        ensure(record["data_status"] == "synthetic" and record["preset"] == preset, preset)
        ensure({Path(v["path"]).name: v["sha256"] for v in record["sources"]} == raw, "Wrong input hashes")
        ensure(record["eis_artists_and_export_verified"], "EIS alignment")
        ensure(len(record["figures"]) == 7, "Expected seven panels")
        for name, row in record["figures"].items():
            ensure(not row["audit"]["warnings"], (name, row["audit"]))
            paths = [folder / "figures" / f"synthetic_{name}.{ext}" for ext in ("png", "pdf", "svg")]
            width = (183 if preset == "nature" else 178) if name == "multipanel" else 89
            validations = validate_exports(paths, dpi=600, width_mm=width, require_text=True)
            for item, path in zip(validations, paths, strict=True):
                ensure(not item["errors"], item)
                ensure(digest(path) == manifest[path.relative_to(output).as_posix()], path.name)
        source = pd.read_csv(INPUT / "synthetic_eis.csv", float_precision="round_trip")
        derived = pd.read_csv(folder / "data/synthetic_nyquist_ordinate.csv", float_precision="round_trip")
        np.testing.assert_array_equal(derived["source_row"], np.arange(1, len(source) + 1))
        definition = record["source_metadata"]["eis"]
        sign = {"Im(Z)": -1, "−Im(Z)": 1, "-Im(Z)": 1}[definition["imaginary_definition"]]
        np.testing.assert_array_equal(derived["plotted_minus_z_imag_ohm"], sign * source[definition["imaginary_column"]])
        print(f"Verified {preset}: 7 plots, 21 files")

    replay = output / "replayed"
    bundle = output / "origin"
    # Only run a builder and helpers identical to the checkout. Do not evaluate strings in Markdown.
    ensure(digest(bundle / "scripts/generate_figures.py") == digest(ROOT / "examples/generate_figures.py"),
           "Unexpected builder")
    expected = {p.name: digest(p) for p in SCRIPTS.glob("*.py")}
    expected["generate_figures.py"] = digest(ROOT / "examples/generate_figures.py")
    ensure(expected == {p.name: digest(p) for p in (bundle / "scripts").glob("*.py")}, "Unexpected Python helper")
    for asset in (SKILL / "assets").iterdir():
        if asset.is_file():
            ensure(digest(bundle / "styles" / asset.name) == digest(asset), "Style copy differs")
    subprocess.run([sys.executable, "-B", "scripts/generate_figures.py", "--data", str(INPUT),
                    "--output", str(replay), "--preset", "origin"], cwd=bundle, check=True)
    for file in (bundle / "figures").glob("synthetic_*"):
        ensure(digest(file) == digest(replay / "figures" / file.name), f"Replay mismatch: {file.name}")
    ensure(raw == {p.name: digest(p) for p in INPUT.glob("synthetic_*")}, "Synthetic inputs changed")
    print("Origin delivery reproduced all 21 files. Source hashes unchanged.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh output from examples/rebuild_gallery.py")
    check(parser.parse_args().output)
