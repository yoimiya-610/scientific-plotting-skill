"""Reusable publication defaults. The calling scientist supplies the semantics."""

import argparse
import json
import string
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

import matplotlib as mpl
from cycler import cycler
from matplotlib import style


ASSETS = Path(__file__).resolve().parents[1] / "assets"
if not ASSETS.is_dir():
    ASSETS = ASSETS.with_name("styles")  # Standalone figure bundle layout.
WIDTHS = {"origin": {"single": 89, "double": 178}, "nature": {"single": 89, "double": 183}}


def load_palettes():
    return json.loads((ASSETS / "palettes.json").read_text(encoding="utf-8"))


@contextmanager
def publication_style(preset="origin", *, style_override=None, use_scienceplots=True):
    """Apply scoped styles, with native defaults if SciencePlots is unavailable."""
    if preset not in WIDTHS:
        raise ValueError(f"Unknown preset {preset!r}; choose from {tuple(WIDTHS)}")
    baseline = []
    if use_scienceplots:
        try:
            package = distribution("SciencePlots")
        except PackageNotFoundError:
            pass
        else:
            # Load the distributed style data directly without running its registration module.
            styles_dir = package.locate_file("scienceplots/styles")
            candidates = [styles_dir / "science.mplstyle", styles_dir / "misc" / "no-latex.mplstyle"]
            if all(path.is_file() for path in candidates):
                baseline.extend(candidates)

    styles = [*baseline, ASSETS / "origin.mplstyle"]
    if preset == "nature":
        styles.append(ASSETS / "nature.mplstyle")
    styles.append({"axes.prop_cycle": cycler(color=load_palettes()["categorical"])})
    if style_override is not None:
        styles.append(style_override)
    with mpl.rc_context(mpl.rcParamsDefault), style.context(styles):
        yield bool(baseline)


def figure_size(column="single", *, height_mm=65, width_mm=None, preset="origin"):
    width = WIDTHS[preset][column] if width_mm is None else width_mm
    if not (0 < width < float("inf") and 0 < height_mm < float("inf")):
        raise ValueError("Figure dimensions must be finite and positive")
    return (width / 25.4, height_mm / 25.4)


def group_styles(groups):
    """Call once with the project-wide ordered group names for stable encodings."""
    palette = load_palettes()
    colors = palette["categorical"]
    markers = palette["markers"]
    linestyles = palette["linestyles"]
    return {
        name: {
            "color": colors[index % len(colors)],
            "marker": markers[index % len(markers)],
            "linestyle": linestyles[index % len(linestyles)],
        }
        for index, name in enumerate(dict.fromkeys(groups))
    }


def panel_letters(axes, *, start=0, fontsize=11, **text_kwargs):
    """Put panel letters in the left title slot so layout engines reserve room."""
    axes = list(axes)
    letters = string.ascii_lowercase[start:start + len(axes)]
    if start < 0 or len(letters) != len(axes):
        raise ValueError("Panel lettering supports a through z")
    return [
        ax.set_title(letter, loc="left", fontsize=fontsize, fontweight="bold", **text_kwargs)
        for ax, letter in zip(axes, letters)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preset", choices=WIDTHS, default="origin")
    parser.add_argument("--column", choices=("single", "double"), default="single")
    parser.add_argument("--height-mm", type=float, default=65)
    args = parser.parse_args()
    with publication_style(args.preset) as scienceplots:
        print(json.dumps({
            "preset": args.preset,
            "size_inches": figure_size(args.column, height_mm=args.height_mm, preset=args.preset),
            "scienceplots": scienceplots,
            "palettes": load_palettes(),
        }, indent=2))


if __name__ == "__main__":
    main()
