"""Reusable publication defaults. The calling scientist supplies the semantics."""

import argparse
import json
import string
import warnings
from copy import deepcopy
from contextlib import contextmanager
from contextvars import ContextVar
from importlib.metadata import PackageNotFoundError, distribution
from math import lcm
from pathlib import Path

import matplotlib as mpl
from cycler import cycler
from matplotlib import style


if __package__:
    from .preferences import enable_fallback, project_file, read_preferences, resolved_fonts
else:
    from preferences import enable_fallback, project_file, read_preferences, resolved_fonts


ASSETS = Path(__file__).resolve().parents[1] / "assets"
if not ASSETS.is_dir():
    ASSETS = ASSETS.with_name("styles")  # Standalone figure bundle layout.
WIDTHS = {
    "origin": {"single": 89, "double": 178},
    "minimal": {"single": 89, "double": 178},
    "nature": {"single": 89, "double": 183},
}
_ACTIVE = ContextVar("publication_preset", default=None)
_PROJECT = ContextVar("plot_project_settings", default=None)


def active_preferences():
    """A builder may use the requested language or conventions without changing the project."""
    return deepcopy(_PROJECT.get() or {})


def load_palettes():
    return json.loads((ASSETS / "palettes.json").read_text(encoding="utf-8"))


@contextmanager
def publication_style(preset=None, *, style_override=None, colors=None, use_scienceplots=True,
                      preferences=None, font_fallback=None):
    """Apply scoped styles, with native defaults if SciencePlots is unavailable."""
    project = read_preferences(preferences)
    preset = preset or project.get("preset", "origin")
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
    styles.append({"axes.prop_cycle": cycler(color=project.get("colors", load_palettes()["categorical"]))})
    styles.append(project.get("rc", {}))
    if "dpi" in project:
        styles.append({"savefig.dpi": project["dpi"]})
    if "transparent" in project:
        styles.append({"savefig.transparent": project["transparent"]})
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
        fallback = project.get("font_fallback", True) if font_fallback is None else font_fallback
        if fallback:
            enable_fallback()
        token = _ACTIVE.set(preset)
        context = _PROJECT.set({**project, "preset": preset, "font_fallback": fallback})
        try:
            yield bool(baseline)
        finally:
            _PROJECT.reset(context)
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
    project = _PROJECT.get() if active == preset else {}
    if width_mm is None and column is None:
        column = project.get("column")
        width_mm = project.get("width_mm")
    if height_mm is None:
        height_mm = project.get("height_mm")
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
    project = (_PROJECT.get() or {}).get("groups", {})
    overrides = overrides or {}
    result, seen = {}, set()
    for index, name in enumerate(dict.fromkeys(groups)):
        user = {**project.get(str(name), {}), **overrides.get(name, {})}
        props = {**{k: seq[index % len(seq)] for k, seq in values.items()}, **user}
        color = mpl.colors.to_rgba(props["color"])
        marker = props["marker"]
        if (color, str(marker)) in seen and "marker" not in user:
            # Line style cannot distinguish two groups in a marker-only scatter plot.
            marker = next((m for m in values["marker"] if (color, str(m)) not in seen), marker)
            props["marker"] = marker
        if (color, str(marker)) in seen:
            warnings.warn(f"Repeated color and marker for {name!r}. Use direct labels or facets for scatter plots.",
                          UserWarning, stacklevel=2)
        seen.add((color, str(marker)))
        result[name] = props
    return result


def grayscale_conflicts(styles, *, encoding="scatter", threshold=0.09):
    """Flag similar relative luminance with identical visible symbols. This is a print heuristic."""
    if encoding not in {"scatter", "line", "both"} or not 0 <= threshold <= 1:
        raise ValueError("Use scatter, line or both and a luminance tolerance between 0 and 1")
    seen, pairs = [], []
    for name, spec in styles.items():
        red, green, blue, alpha = mpl.colors.to_rgba(spec["color"])
        rgb = [v * alpha + 1 - alpha for v in (red, green, blue)]  # White paper.
        linear = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in rgb]
        luminance = sum(w * x for w, x in zip((.2126, .7152, .0722), linear))
        visible = (spec.get("marker") if encoding != "line" else None,
                   spec.get("linestyle") if encoding != "scatter" else None)
        for label, level, symbols in seen:
            if symbols == visible and abs(level - luminance) <= threshold:
                pairs.append((label, name))
        seen.append((name, luminance, visible))
    return pairs


def facet_axes(groups, *, columns=None, height_mm=54, sharex=True, sharey=True):
    """Return a labeled small-multiple grid keyed by sample, in first-appearance order."""
    from math import ceil, sqrt
    import matplotlib.pyplot as plt

    labels = list(dict.fromkeys(groups))
    if not labels or (columns is not None and (type(columns) is not int or columns <= 0)):
        raise ValueError("Facets require sample labels and a positive column count")
    count = min(len(labels), columns or min(3, ceil(sqrt(len(labels)))))
    rows = ceil(len(labels) / count)
    size = figure_size("single" if count == 1 else "double", height_mm=height_mm * rows)
    fig, axes = plt.subplots(rows, count, sharex=sharex, sharey=sharey, squeeze=False,
                             figsize=size, layout="constrained")
    panels = dict(zip(labels, axes.flat))
    for sample, ax in panels.items():
        ax.set_title(str(sample))
    for unused in list(axes.flat)[len(labels):]:
        fig.delaxes(unused)
    return fig, panels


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
    labels = []
    for ax, letter in zip(axes, letters):
        location = text_kwargs["loc"]
        if not ax.get_title(loc=location):
            labels.append(ax.set_title(letter, **text_kwargs))
            continue
        # Preserve an occupied title. Give the panel label its own row above it.
        opts = {k: v for k, v in text_kwargs.items() if k not in {"loc", "pad", "y"}}
        x = {"left": 0, "center": 0.5, "right": 1}[location]
        opts.setdefault("ha", location)
        opts.setdefault("va", "bottom")
        dy = text_kwargs.get("pad", mpl.rcParams["axes.titlepad"]) + ax.title.get_fontsize() * 1.5
        labels.append(ax.annotate(letter, (x, 1), xycoords="axes fraction", xytext=(0, dy),
                                  textcoords="offset points", annotation_clip=False, **opts))
    return labels


def add_style_arguments(parser):
    parser.add_argument("--preset", choices=WIDTHS)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--preferences", type=Path, help="Project settings (default: ./scientific-plotting.json)")
    source.add_argument("--no-preferences", action="store_true", help="Ignore project JSON")
    parser.add_argument("--font-fallback", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--style-override", type=Path, help="Trusted local Matplotlib style overlay")
    parser.add_argument("--colors", nargs="+", help="Color cycle, e.g. navy darkorange")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--column", choices=("single", "double"))
    size.add_argument("--width-mm", type=float)
    parser.add_argument("--height-mm", type=float)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_style_arguments(parser)
    parser.add_argument("--init-preferences", type=Path, help="Create a new editable JSON template without overwriting")
    args = parser.parse_args()
    if args.init_preferences:
        template = ASSETS.parent / "examples" / "project-preferences.json"
        settings = read_preferences(template) if template.is_file() else {"preset": "origin", "groups": {}}
        with args.init_preferences.open("x", encoding="utf-8") as handle:
            json.dump(settings, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return
    with publication_style(args.preset, style_override=args.style_override, colors=args.colors,
                           preferences=project_file(args), font_fallback=args.font_fallback) as scienceplots:
        palettes = load_palettes()
        cycle = mpl.rcParams["axes.prop_cycle"].by_key()
        for key, name in (("color", "categorical"), ("marker", "markers"), ("linestyle", "linestyles")):
            if key in cycle:
                palettes[name] = cycle[key]
        print(json.dumps({
            "preset": _ACTIVE.get(),
            "preferences": active_preferences(),
            "resolved_fonts": resolved_fonts(),
            "size_inches": figure_size(args.column, height_mm=args.height_mm, width_mm=args.width_mm),
            "scienceplots": scienceplots,
            "palettes": palettes,
            "cmap": mpl.rcParams["image.cmap"],
            "dpi": mpl.rcParams["savefig.dpi"],
            "transparent": mpl.rcParams["savefig.transparent"],
        }, indent=2))


if __name__ == "__main__":
    main()
