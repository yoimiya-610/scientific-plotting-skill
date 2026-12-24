"""Reusable publication defaults. The calling scientist supplies the semantics."""

import argparse
import json
import string
from contextlib import contextmanager
from contextvars import ContextVar
from importlib.metadata import PackageNotFoundError, distribution
from math import lcm
from pathlib import Path

import matplotlib as mpl
from cycler import cycler
from matplotlib import style


ASSETS = Path(__file__).resolve().parents[1] / "assets"
if not ASSETS.is_dir():
    ASSETS = ASSETS.with_name("styles")  # Standalone figure bundle layout.
WIDTHS = {
    "origin": {"single": 89, "double": 178},
    "minimal": {"single": 89, "double": 178},
    "nature": {"single": 89, "double": 183},
}
_ACTIVE = ContextVar("publication_preset", default=None)


def load_palettes():
    return json.loads((ASSETS / "palettes.json").read_text(encoding="utf-8"))


@contextmanager
def publication_style(preset="origin", *, style_override=None, colors=None, use_scienceplots=True):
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
    if preset != "origin":
        styles.append(ASSETS / f"{preset}.mplstyle")
    styles.append({"axes.prop_cycle": cycler(color=load_palettes()["categorical"])})
    if style_override is not None:
        if isinstance(style_override, (str, Path)):
            path = Path(style_override)
            if path.is_file():
                style_override = mpl.rc_params_from_file(path, fail_on_error=True, use_default_template=False)
            elif style_override not in style.available:
                raise FileNotFoundError(path)
        styles.append(style_override)
    with mpl.rc_context(mpl.rcParamsDefault), style.context(styles):
        if colors is not None:
            colors = [colors] if isinstance(colors, str) else list(colors)
            if not colors:
                raise ValueError("Supply at least one color")
            # Keep any marker and dash sequences provided by the style.
            cycle = mpl.rcParams["axes.prop_cycle"].by_key()
            cycle["color"] = colors
            length = lcm(*(len(values) for values in cycle.values()))
            mpl.rcParams["axes.prop_cycle"] = cycler(**{
                key: values * (length // len(values)) for key, values in cycle.items()
            })
        token = _ACTIVE.set(preset)
        try:
            yield bool(baseline)
        finally:
            _ACTIVE.reset(token)


def export_dpi(fig):
    """Respect a styled 'figure' DPI while retaining 600 DPI for an unstyled call."""
    dpi = mpl.rcParams["savefig.dpi"]
    if dpi == "figure":
        return fig.dpi if _ACTIVE.get() else 600
    return dpi


def figure_size(column=None, *, height_mm=None, width_mm=None, preset=None):
    """Return inches. Explicit dimensions win over column widths and styled figsize."""
    active = _ACTIVE.get()
    preset = preset or active or "origin"
    if preset not in WIDTHS or column not in (None, "single", "double"):
        raise ValueError("Choose a supported preset and a single or double column")
    styled = mpl.rcParams["figure.figsize"] if active == preset else (89 / 25.4, 65 / 25.4)
    if width_mm is None:
        width_mm = WIDTHS[preset][column] if column else styled[0] * 25.4
    if height_mm is None:
        height_mm = styled[1] * 25.4
    if not (0 < width_mm < float("inf") and 0 < height_mm < float("inf")):
        raise ValueError("Figure dimensions must be finite and positive")
    return (width_mm / 25.4, height_mm / 25.4)


def group_styles(groups, *, overrides=None):
    """Assign project-wide encodings once. Per-group tweaks override the active cycle."""
    palette = load_palettes()
    cycle = mpl.rcParams["axes.prop_cycle"].by_key() if _ACTIVE.get() else {}
    values = {
        "color": cycle.get("color", palette["categorical"]),
        "marker": cycle.get("marker", palette["markers"]),
        "linestyle": cycle.get("linestyle", palette["linestyles"]),
    }
    overrides = overrides or {}
    return {
        name: {**{k: seq[i % len(seq)] for k, seq in values.items()}, **overrides.get(name, {})}
        for i, name in enumerate(dict.fromkeys(groups))
    }


def panel_letters(axes, *, start=0, fontsize=None, **text_kwargs):
    """Put panel letters in the left title slot so layout engines reserve room."""
    axes = list(axes)
    letters = string.ascii_lowercase[start:start + len(axes)]
    if start < 0 or len(letters) != len(axes):
        raise ValueError("Panel lettering supports a through z")
    text_kwargs.setdefault("loc", "left")
    if "weight" not in text_kwargs:
        text_kwargs.setdefault("fontweight", "bold")
    if "size" not in text_kwargs:
        text_kwargs["fontsize"] = fontsize if fontsize is not None else (7 if _ACTIVE.get() == "nature" else 11)
    return [
        ax.set_title(letter, **text_kwargs)
        for ax, letter in zip(axes, letters)
    ]


def add_style_arguments(parser):
    parser.add_argument("--preset", choices=WIDTHS, default="origin")
    parser.add_argument("--style-override", type=Path, help="Trusted local Matplotlib style overlay")
    parser.add_argument("--colors", nargs="+", help="Color cycle, e.g. navy darkorange")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--column", choices=("single", "double"))
    size.add_argument("--width-mm", type=float)
    parser.add_argument("--height-mm", type=float)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_style_arguments(parser)
    args = parser.parse_args()
    with publication_style(args.preset, style_override=args.style_override, colors=args.colors) as scienceplots:
        palettes = load_palettes()
        cycle = mpl.rcParams["axes.prop_cycle"].by_key()
        for key, name in (("color", "categorical"), ("marker", "markers"), ("linestyle", "linestyles")):
            if key in cycle:
                palettes[name] = cycle[key]
        print(json.dumps({
            "preset": args.preset,
            "size_inches": figure_size(args.column, height_mm=args.height_mm, width_mm=args.width_mm),
            "scienceplots": scienceplots,
            "palettes": palettes,
            "cmap": mpl.rcParams["image.cmap"],
            "dpi": mpl.rcParams["savefig.dpi"],
            "transparent": mpl.rcParams["savefig.transparent"],
        }, indent=2))


if __name__ == "__main__":
    main()
