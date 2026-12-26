"""Measure exported figure files and audit common Matplotlib layout defects."""

import argparse
import json
import math
import re
import warnings
from pathlib import Path


def _tick_overlap(axis, renderer, horizontal):
    boxes = [t.get_window_extent(renderer) for t in axis.get_ticklabels(which="both")
             if t.get_visible() and t.get_text().strip()]
    # Compare neighbours along each edge, including top and right labels.
    boxes.sort(key=lambda box: box.x0 if horizontal else box.y0)
    for i, box in enumerate(boxes):
        for other in boxes[i + 1:]:
            if (other.x0 >= box.x1 if horizontal else other.y0 >= box.y1):
                break
            if box.overlaps(other):
                return True
    return False


def _check_data(ax, renderer):
    """Count finite vertices outside the current view, including a segment crossing a legend."""
    import numpy as np
    from matplotlib.collections import PathCollection

    legend = ax.get_legend()
    box = legend.get_window_extent(renderer) if legend is not None and legend.get_visible() else None
    if box is not None and not box.overlaps(ax.bbox):
        box = None
    covered = False
    outside = total = 0

    def measure(data, transform, path=None):
        nonlocal covered, outside, total
        coords = np.ma.asarray(data, dtype=float).filled(np.nan)
        finite = coords[np.isfinite(coords).all(axis=1)]
        if not len(finite):
            return
        pixels = transform.transform(finite)
        visible = ((pixels[:, 0] >= ax.bbox.x0 - 0.5) & (pixels[:, 0] <= ax.bbox.x1 + 0.5)
                   & (pixels[:, 1] >= ax.bbox.y0 - 0.5) & (pixels[:, 1] <= ax.bbox.y1 + 0.5))
        outside += int((~visible).sum())
        total += len(finite)
        if box is not None:
            if ((pixels[:, 0] >= box.x0) & (pixels[:, 0] <= box.x1)
                    & (pixels[:, 1] >= box.y0) & (pixels[:, 1] <= box.y1) & visible).any():
                covered = True
            if path is not None and transform.transform_path(path).intersects_bbox(box, filled=False):
                covered = True

    for line in ax.lines:
        if line.get_visible() and line.get_transform() == ax.transData:
            measure(line.get_xydata(), line.get_transform(),
                    line.get_path() if line.get_linestyle().lower() != "none" else None)
    for points in ax.collections:
        if (isinstance(points, PathCollection) and points.get_visible()
                and points.get_offset_transform() == ax.transData):
            measure(points.get_offsets(), points.get_offset_transform())
    return dict(visible_vertices=total - outside, outside_vertices=outside, legend_covers_data=covered)


def audit_figure(fig, *, axes=None, check_labels=True):
    """Inspect rendered bounding boxes and Cartesian axis labels on an Agg canvas."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    previous = fig.canvas
    canvas = FigureCanvasAgg(fig)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            canvas.draw()
        renderer = canvas.get_renderer()
        messages = list(dict.fromkeys(str(item.message) for item in caught))
        glyphs = [message for message in messages if "Glyph " in message and "missing" in message]
        report = {"warnings": messages, "missing_glyphs": glyphs, "axes": [],
                  "count_basis": "Line and scatter vertices may repeat endpoints. Use original rows for observations."}
        if not fig.axes and not any(text.get_text().strip() for text in fig.texts) and not fig.images:
            report["warnings"].append("No axes, text or images. Check for a blank figure.")
        width, height = fig.bbox.size
        tolerance_px = 2

        def outside(box):
            return box is not None and (
                box.x0 < -tolerance_px or box.y0 < -tolerance_px
                or box.x1 > width + tolerance_px or box.y1 > height + tolerance_px
            )

        for item in [*fig.texts, *fig.legends]:
            if item.get_visible() and outside(item.get_window_extent(renderer)):
                report["warnings"].append(f"figure {type(item).__name__}: may extend beyond the page")
        for number, ax in enumerate(fig.axes if axes is None else axes, 1):
            if not ax.get_visible():
                continue
            label = f"axes {number}"
            is_cartesian = ax.name == "rectilinear" and ax.get_label() != "<colorbar>"
            observations = _check_data(ax, renderer) if is_cartesian else {}
            if observations.get("outside_vertices"):
                report["warnings"].append(f"{label}: {observations['outside_vertices']} finite data vertices outside "
                                          "current limits. Disclose intentional zooms.")
            if observations.get("legend_covers_data"):
                report["warnings"].append(f"{label}: legend may cover plotted data")
            if is_cartesian and ax.axison:
                for dim, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
                    if not axis.get_visible():
                        continue
                    if _tick_overlap(axis, renderer, dim == "x"):
                        report["warnings"].append(f"{label}: possible overlapping {dim} tick labels")
                    siblings = getattr(ax, f"get_shared_{dim}_axes")().get_siblings(ax)
                    labelled = any(s.get_visible() and getattr(s, f"get_{dim}label")().strip() for s in siblings)
                    common = getattr(fig, f"get_sup{dim}label", lambda: "")()
                    if check_labels and not (labelled or common):
                        report["warnings"].append(f"{label}: check missing {dim} label")
            if outside(ax.get_tightbbox(renderer)):
                report["warnings"].append(f"{label}: decorations may extend beyond the page")
            report["axes"].append({**observations, "x_limits": list(map(float, ax.get_xlim())),
                                   "y_limits": list(map(float, ax.get_ylim())), "projection": ax.name, "x_label": ax.get_xlabel(), "y_label": ax.get_ylabel(),
                                   "x_scale": ax.get_xscale(), "y_scale": ax.get_yscale()})
        return report
    finally:
        fig.set_canvas(previous)


def improve_layout(fig):
    """Opt-in cosmetic changes. Keep original bounds, data, labels, and any already clear legends."""
    before = audit_figure(fig)
    changed = []
    for index, ax in enumerate(fig.axes, 1):
        if not ax.get_visible():
            continue
        legend = ax.get_legend()
        if legend and any(w.startswith(f"axes {index}: legend") for w in before["warnings"]):
            legend.set_loc("best")
            changed.append(f"axes {index}: legend moved to best available position")
        if any(w.startswith(f"axes {index}: possible overlapping x") for w in before["warnings"]):
            labels = [label for label in ax.get_xticklabels() if label.get_visible()]
            if labels and all(label.get_rotation() == 0 for label in labels):
                for label in labels:
                    label.set_rotation(35)
                    label.set_horizontalalignment("right")
                    label.set_rotation_mode("anchor")
                changed.append(f"axes {index}: x tick labels rotated 35 degrees")
    return {"before": before["warnings"], "changes": changed, "after": audit_figure(fig)}


def _visible_svg_text(element, parent_text=False):
    tag = element.tag.rpartition("}")[2]
    if tag in {"defs", "symbol", "clipPath", "mask", "metadata", "title", "desc", "style", "script"}:
        return 0
    style = dict(item.split(":", 1) for item in element.get("style", "").split(";") if ":" in item)
    props = {**element.attrib, **{k.strip(): v.strip() for k, v in style.items()}}
    if (props.get("display") == "none" or props.get("visibility") in {"hidden", "collapse"}
            or props.get("opacity") in {"0", "0.0", "0%"}):
        return 0
    text = parent_text or tag == "text"
    visible = text and bool((element.text or "").strip())
    child_count = 0
    for child in element:
        child_count += _visible_svg_text(child, text)
        visible |= text and bool((child.tail or "").strip())
    if tag == "text":
        return int(visible or child_count > 0)
    return int(visible) + child_count


def _svg_mm(value):
    match = re.fullmatch(r"\s*([0-9.eE+-]+)(pt|px|mm|cm|in|pc)?\s*", value)
    if not match:
        raise ValueError(f"SVG has no absolute dimension: {value!r}")
    factors = {"pt": 25.4 / 72, "px": 25.4 / 96, "mm": 1, "cm": 10, "in": 25.4, "pc": 25.4 / 6}
    return float(match[1]) * factors[match[2] or "px"]


def inspect_export(path):
    path = Path(path)
    suffix = path.suffix.lower()
    result = {"file": str(path), "bytes": path.stat().st_size}
    if suffix in {".png", ".tiff", ".tif"}:
        from PIL import Image

        with Image.open(path) as image:
            expected_format = "PNG" if suffix == ".png" else "TIFF"
            if image.format != expected_format:
                raise ValueError(f"Expected {expected_format}, found {image.format}")
            result["pixels"] = list(image.size)
            result["dpi"] = [float(value) for value in image.info.get("dpi", ())]
            if len(result["dpi"]) == 2 and min(result["dpi"]) > 0:
                result["size_mm"] = [pixels / dpi * 25.4 for pixels, dpi in zip(image.size, result["dpi"])]
            image.verify()
        with Image.open(path) as image:
            image.load()
            bands = image.convert("RGBA").getextrema()
            result["blank"] = bands[3][1] == 0 or all(lo == hi for lo, hi in bands)
    elif suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path, strict=True)
        if len(reader.pages) != 1:
            raise ValueError("Expected a single-page figure PDF")
        page = reader.pages[0]
        media, crop = page.mediabox, page.cropbox
        scale = float(page.user_unit) * 25.4 / 72

        def size(w, h):
            dims = [float(w) * scale, float(h) * scale]
            return dims[::-1] if page.rotation % 180 else dims

        width = min(media.right, crop.right) - max(media.left, crop.left)
        height = min(media.top, crop.top) - max(media.bottom, crop.bottom)
        result["media_size_mm"] = size(media.width, media.height)
        result["crop_size_mm"] = size(crop.width, crop.height)
        result["size_mm"] = size(width, height)
        result["cropped"] = result["media_size_mm"] != result["size_mm"]
        fonts = page.get("/Resources", {}).get_object().get("/Font", {}) if "/Resources" in page else {}
        result["font_subtypes"] = sorted({str(font.get_object().get("/Subtype")) for font in fonts.get_object().values()}) if fonts else []
        result["extractable_text"] = bool(page.extract_text().strip())
    elif suffix == ".svg":
        from defusedxml.ElementTree import parse

        root = parse(path).getroot()
        tag = "{http://www.w3.org/2000/svg}"
        if root.tag != f"{tag}svg":
            raise ValueError("Root element is not SVG")
        result["size_mm"] = [_svg_mm(root.get(name, "")) for name in ("width", "height")]
        result["text_elements"] = _visible_svg_text(root)
        result["image_elements"] = sum(1 for _ in root.iter(f"{tag}image"))
    else:
        raise ValueError(f"Unsupported figure format {suffix!r}")
    if "size_mm" in result and not all(math.isfinite(dim) and dim > 0 for dim in result["size_mm"]):
        raise ValueError("Invalid physical dimensions")
    return result


def validate_exports(paths, *, dpi=None, width_mm=None, height_mm=None, require_text=False):
    from pypdf.errors import PdfReadError
    from xml.etree.ElementTree import ParseError

    for name, value in (("DPI", dpi), ("width", width_mm), ("height", height_mm)):
        if value is not None and not (math.isfinite(value) and value > 0):
            raise ValueError(f"Expected {name} must be finite and positive")
    reports = []
    for path in paths:
        errors = []
        try:
            info = inspect_export(path)
        except (OSError, ValueError, TypeError, EOFError, SyntaxError, PdfReadError, ParseError) as error:
            reports.append({"file": str(path), "errors": [str(error)]})
            continue
        if info.get("blank"):
            errors.append("Raster has no visible variation. Check for a blank figure.")
        for index, (name, target) in enumerate((("width", width_mm), ("height", height_mm))):
            # Raster dimensions are rounded to whole pixels, including for screen exports.
            tolerance = 0.15
            if "size_mm" in info and "dpi" in info:
                tolerance = max(tolerance, 25.4 / info["dpi"][index])
            if target is not None and ("size_mm" not in info or abs(info["size_mm"][index] - target) > tolerance):
                errors.append(f"Unexpected physical {name}; expected {target} mm")
        if dpi is not None and "dpi" in info and (len(info["dpi"]) != 2 or any(abs(value - dpi) > 1 for value in info["dpi"])):
            errors.append(f"Expected raster resolution of {dpi} DPI")
        if require_text and (info.get("extractable_text") is False or info.get("text_elements") == 0):
            errors.append("Expected editable or extractable vector text")
        info["errors"] = errors
        reports.append(info)
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--dpi", type=float)
    parser.add_argument("--width-mm", type=float)
    parser.add_argument("--height-mm", type=float)
    parser.add_argument("--require-text", action="store_true")
    args = parser.parse_args()
    reports = validate_exports(args.files, dpi=args.dpi, width_mm=args.width_mm,
                               height_mm=args.height_mm, require_text=args.require_text)
    print(json.dumps(reports, indent=2))
    return int(any(row["errors"] for row in reports))


if __name__ == "__main__":
    raise SystemExit(main())
