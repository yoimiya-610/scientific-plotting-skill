"""Measure exported figure files and audit common Matplotlib layout defects."""

import argparse
import json
import math
import re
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


def audit_figure(fig, *, axes=None, check_labels=True):
    """Inspect rendered bounding boxes and Cartesian axis labels on an Agg canvas."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    previous = fig.canvas
    canvas = FigureCanvasAgg(fig)
    try:
        canvas.draw()
        renderer = canvas.get_renderer()
        report = {"warnings": [], "axes": []}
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
            report["axes"].append({"projection": ax.name, "x_label": ax.get_xlabel(), "y_label": ax.get_ylabel(),
                                   "x_scale": ax.get_xscale(), "y_scale": ax.get_yscale()})
        return report
    finally:
        fig.set_canvas(previous)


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
    elif suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path, strict=True)
        if len(reader.pages) != 1:
            raise ValueError("Expected a single-page figure PDF")
        page = reader.pages[0]
        result["size_mm"] = [float(dim) * float(page.user_unit) * 25.4 / 72 for dim in (page.mediabox.width, page.mediabox.height)]
        if page.rotation % 180:
            result["size_mm"].reverse()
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
        result["text_elements"] = sum(1 for _ in root.iter(f"{tag}text"))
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
        except (OSError, ValueError, SyntaxError, PdfReadError, ParseError) as error:
            reports.append({"file": str(path), "errors": [str(error)]})
            continue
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
