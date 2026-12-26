"""Rebuild all 21 gallery panels, the style comparison and a SHA-256 manifest in a fresh directory."""

import argparse
import json
from pathlib import Path

import generate_figures as gallery
import matplotlib.pyplot as plt
from export_figure import export_figure
from inspect_data import sha256_file
from plot_utils import group_styles, publication_style
from preferences import available_cjk_font
from validate_figure import audit_figure


def style_comparison(data, destination):
    tables, metadata = gallery.read_inputs(data)
    use_chinese = bool(available_cjk_font())
    with publication_style():
        fig = plt.figure(figsize=(10.47, 2.85))
        try:
            for index, preset in enumerate(("origin", "minimal", "nature")):
                cn = preset == "minimal" and use_chinese
                override = {"font.family": "serif"} if preset == "nature" else None
                colors = {"minimal": ["#21458e", "#ae315e"], "nature": ["#181e25", "#666f78"]}.get(preset)
                with publication_style(preset, colors=colors, style_override=override):
                    ax = fig.add_axes([.054 + index * .331, .18, .271, .702])
                    styles = group_styles(tables["cv"]["sample"])
                    gallery.plot_cv(ax, tables["cv"], gallery._cv_protocol(metadata), styles)
                    ax.set_title(preset.capitalize(), loc="left", pad=8, fontfamily="DejaVu Sans",
                                 fontsize=10, fontweight="bold")
                    if cn:
                        ref = metadata["cv"].get("potential_reference")
                        ax.set(xlabel=f"电位 (V vs {ref})" if ref else "电位 (V，参比未知)", ylabel="电流 (mA)")
                        for label in ax.get_legend().get_texts():
                            label.set_text(label.get_text().replace("Sample", "样品"))
                    for label in ax.get_legend().get_texts():
                        label.set_fontsize(7.5 if preset != "nature" else 6)
            files = export_figure(fig, destination, formats=["png", "pdf", "svg"], dpi=200, strict=True)
            return {"chinese_available": use_chinese, "audit": audit_figure(fig),
                    "files": [f.name for f in files.values()]}
        finally:
            plt.close(fig)


def rebuild(output, data=gallery.DEFAULT_DATA):
    output = Path(output).resolve()
    data = Path(data).resolve()
    if output.is_relative_to(data) or data.is_relative_to(output):
        raise ValueError("Keep the build separate from the synthetic inputs")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("Choose a fresh gallery output directory")
    output.mkdir(exist_ok=True, parents=True)
    sources = {p: sha256_file(p) for p in data.glob("synthetic_*") if p.is_file()}
    figures = {}
    for preset in ("origin", "minimal", "nature"):
        report = gallery.run(data, output / preset, preset=preset, overwrite=False)
        for name, record in report.items():
            if record["audit"]["warnings"]:
                raise RuntimeError(f"{preset}/{name}: {record['audit']['warnings']}")
            for item in record["exports"]:
                path = output / preset / item["file"]
                figures[path.relative_to(output).as_posix()] = sha256_file(path)
        print(f"{preset}: {len(report)} synthetic figures", flush=True)
    if len(figures) != 63:
        raise RuntimeError(f"Expected 63 regular gallery files, received {len(figures)}")
    banner = style_comparison(data, output / "synthetic-cv-styles")
    if not all(sha256_file(p) == digest for p, digest in sources.items()):
        raise RuntimeError("A synthetic input changed")
    (output / "sha256.json").write_text(json.dumps(figures, indent=2) + "\n", encoding="utf-8")
    (output / "banner.json").write_text(json.dumps(banner, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return figures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=gallery.DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=gallery.ROOT / "output" / "gallery")
    args = parser.parse_args()
    rebuilt = rebuild(args.output, args.data)
    print(f"Rebuilt {len(rebuilt)} regular files plus the three-format comparison in {args.output}")
