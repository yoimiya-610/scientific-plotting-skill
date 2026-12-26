"""Small, portable project preferences. Never execute a project config file."""

import json
from functools import lru_cache
from math import isfinite
from pathlib import Path

import matplotlib as mpl
from matplotlib import font_manager as fm
from matplotlib.markers import MarkerStyle

DEFAULT_FILE = "scientific-plotting.json"
FORMATS = ("png", "pdf", "svg", "tiff")
CJK_FAMILIES = ("Microsoft YaHei", "Noto Sans SC", "Noto Sans CJK SC", "Source Han Sans SC",
                "PingFang SC", "Heiti SC", "WenQuanYi Zen Hei", "SimHei", "DengXian",
                "Microsoft JhengHei", "Arial Unicode MS", "Noto Sans CJK JP", "Hiragino Sans")
FIELDS = {"preset", "colors", "groups", "rc", "width_mm", "height_mm", "column", "dpi",
          "transparent", "formats", "also_transparent_png", "font_fallback", "language"}
# JSON auto-discovery must never configure TeX, external programs, backends or output paths.
RC_KEYS = {
    "font.family", "font.sans-serif", "font.serif", "font.size", "font.weight", "mathtext.fontset",
    "axes.edgecolor", "axes.facecolor", "axes.labelcolor", "axes.labelsize", "axes.linewidth",
    "axes.titlesize", "axes.grid", "axes.spines.top", "axes.spines.right", "axes.unicode_minus",
    "figure.facecolor", "legend.fontsize", "legend.frameon", "legend.loc", "lines.linewidth",
    "lines.markersize", "lines.linestyle", "lines.marker", "xtick.direction", "ytick.direction",
    "xtick.labelsize", "ytick.labelsize", "text.color", "image.cmap", "grid.alpha", "grid.color",
}


def _unique_keys(items):
    mapping = {}
    for name, value in items:
        if name in mapping:
            raise ValueError(f"Duplicate preference {name!r}")
        mapping[name] = value
    return mapping


def read_preferences(source=None):
    if source is None:
        return {}
    if isinstance(source, (str, Path)):
        with Path(source).open(encoding="utf-8-sig") as file:
            source = json.load(file, object_pairs_hook=_unique_keys)
    if not isinstance(source, dict):
        raise ValueError("Project preferences must be a JSON object")
    prefs = dict(source)
    extra = set(prefs) - FIELDS
    if extra:
        raise ValueError(f"Unknown project settings: {sorted(extra)}")
    for field, choices in (("column", ("single", "double")), ("preset", ("origin", "minimal", "nature"))):
        if field in prefs and prefs[field] not in choices:
            raise ValueError(f"Invalid {field}: use one of {choices}")
    if "language" in prefs and (not isinstance(prefs["language"], str) or not prefs["language"].strip()):
        raise ValueError("Use a nonempty language value")
    if "width_mm" in prefs and "column" in prefs:
        raise ValueError("Choose width_mm or column in the project settings")
    for key in ("width_mm", "height_mm", "dpi"):
        if key in prefs and (type(prefs[key]) not in (int, float) or not isfinite(prefs[key]) or prefs[key] <= 0):
            raise ValueError(f"{key} must be finite and positive")
    for key in ("transparent", "also_transparent_png", "font_fallback"):
        if key in prefs and type(prefs[key]) is not bool:
            raise ValueError(f"{key} must be true or false")
    for key in ("formats", "colors"):
        if key in prefs and (not isinstance(prefs[key], list) or not prefs[key]):
            raise ValueError(f"{key} must be a nonempty list")
    for fmt in prefs.get("formats", []):
        if fmt not in FORMATS:
            raise ValueError(f"Unknown export format {fmt!r}")
    for color in prefs.get("colors", []):
        mpl.colors.to_rgba(color)
    groups = prefs.get("groups", {})
    if not isinstance(groups, dict):
        raise ValueError("groups must be an object mapping sample names to style properties")
    for sample, props in groups.items():
        if not isinstance(props, dict) or set(props) - {"color", "marker", "linestyle"}:
            raise ValueError(f"Invalid group style for {sample}")
        if "color" in props:
            mpl.colors.to_rgba(props["color"])
        if "marker" in props:
            MarkerStyle(props["marker"])
        if "linestyle" in props:
            mpl.rcParams.validate["lines.linestyle"](props["linestyle"])
    rc = prefs.get("rc", {})
    if not isinstance(rc, dict) or set(rc) - RC_KEYS:
        raise ValueError("Use supported presentation settings only in project rc")
    for key, value in rc.items():
        mpl.rcParams.validate[key](value)
    return prefs


def project_file(args):
    if args.no_preferences:
        return None
    if args.preferences is not None:
        return args.preferences
    local = Path.cwd() / DEFAULT_FILE
    return local if local.is_file() else None


@lru_cache(maxsize=1)
def available_cjk_font():
    installed = {font.name for font in fm.fontManager.ttflist}
    for name in CJK_FAMILIES:
        if name not in installed:
            continue
        try:
            font = fm.get_font(fm.findfont(fm.FontProperties(family=[name]), fallback_to_default=False))
            if all(font.get_char_index(ord(ch)) for ch in "时间电流"):
                return name
        except (ValueError, OSError, RuntimeError):
            continue
    return None


def resolved_fonts():
    """Resolve actual installed families for the active text stack, in preference order."""
    seen = []
    for family in mpl.rcParams["font.family"]:
        prop = fm.FontProperties(family=[family])
        try:
            name = fm.get_font(fm.findfont(prop, fallback_to_default=False)).family_name
        except (ValueError, OSError, RuntimeError):
            continue
        if name not in seen:
            seen.append(name)
    return seen


def enable_fallback():
    base = list(mpl.rcParams["font.family"])
    for name in (available_cjk_font(), "DejaVu Sans"):
        if name and name not in base and name not in resolved_fonts():
            base.append(name)
    mpl.rcParams["font.family"] = base
