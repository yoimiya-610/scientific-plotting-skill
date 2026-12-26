"""Export a Matplotlib figure at its authored physical dimensions."""

import argparse
import errno
import hashlib
import json
import math
import warnings
import os
import runpy
import shutil
import sys
from pathlib import Path
from tempfile import mkstemp


FORMATS = {"png", "pdf", "svg", "tiff"}


def _publish_new(source, target):
    try:
        target.hardlink_to(source)
        return
    except OSError as error:
        unsupported = {errno.ENOSYS, errno.ENOTSUP, errno.EXDEV, errno.EPERM}
        if error.errno not in unsupported and getattr(error, "winerror", None) not in {1, 50}:
            raise
    # An exclusive destination also works on filesystems that do not support hard links.
    with source.open("rb") as original:
        destination = target.open("xb")
        try:
            with destination:
                shutil.copyfileobj(original, destination)
        except BaseException:
            target.unlink(missing_ok=True)
            raise


def _temporary(parent, suffix):
    fd, name = mkstemp(dir=parent, prefix=".figure-", suffix=suffix)
    os.close(fd)
    return Path(name)


def _publish_batch(staged, targets, overwrite):
    """Roll back earlier replacements on a catchable error. Never remove a failed recovery backup."""
    previous = {}
    published = []
    keep = set()
    try:
        if overwrite:
            for target in targets:
                if target.is_file():
                    backup = _temporary(target.parent, ".backup")
                    previous[target] = backup
                    shutil.copy2(target, backup)
        for source, target in zip(staged, targets, strict=True):
            if target in previous:
                if target.is_symlink():
                    raise FileExistsError(target)
                source.replace(target)
            else:
                _publish_new(source, target)
            published.append(target)
    except BaseException as cause:
        failures = []
        for target in reversed(published):
            try:
                if target in previous:
                    os.replace(previous[target], target)
                else:
                    target.unlink(missing_ok=True)
            except OSError as error:
                backup = previous.get(target)
                if backup:
                    keep.add(backup)
                failures.append(f"{target}: {error}. Recovery copy: {backup}")
        if failures:
            raise RuntimeError("Incomplete rollback. " + " | ".join(failures)) from cause
        raise
    finally:
        for backup in previous.values():
            if backup not in keep:
                backup.unlink(missing_ok=True)


def _helpers():
    if __package__:
        from . import plot_utils, validate_figure
    else:
        import plot_utils, validate_figure
    return plot_utils, validate_figure


def export_figure(fig, destination, *, formats=None, dpi=None, transparent=None,
                  protected_sources=(), overwrite=False, also_transparent_png=None, report=False,
                  strict=False, auto_layout=False):
    """Stage, optionally validate and publish a recoverable set. The return mapping contains image files only."""
    import matplotlib as mpl

    helpers, validator = _helpers()
    settings = helpers.active_preferences()
    dpi = helpers.export_dpi(fig) if dpi is None else dpi
    transparent = mpl.rcParams["savefig.transparent"] if transparent is None else transparent
    if also_transparent_png is None:
        also_transparent_png = settings.get("also_transparent_png", False)
    if formats is None:
        formats = settings.get("formats", ("png", "pdf", "svg"))
    base = Path(destination)
    if isinstance(formats, str):
        formats = [formats]
    selected = tuple(dict.fromkeys(fmt.lower() for fmt in formats))
    if base.suffix or not selected or set(selected) - FORMATS or not math.isfinite(dpi) or dpi <= 0:
        raise ValueError("Use an extensionless destination, supported formats, and positive DPI")
    images = {fmt: base.with_suffix(f".{fmt}") for fmt in selected}
    if also_transparent_png:
        images["transparent_png"] = base.with_name(base.name + "_transparent.png")
    targets = list(images.values())
    if report:
        targets.append(base.with_suffix(".plot.json"))
    protected = {Path(path).resolve() for path in protected_sources}
    for target in targets:
        if target.resolve() in protected:
            raise ValueError(f"Output would replace an input file: {target}")
        if target.is_symlink() or (target.exists() and (not overwrite or not target.is_file())):
            raise FileExistsError(target)

    base.parent.mkdir(parents=True, exist_ok=True)
    staged, records = [], []
    diagnostics = {}
    if auto_layout:
        diagnostics["layout"] = validator.improve_layout(fig)
    if report or strict:
        diagnostics["audit"] = validator.audit_figure(fig)
        if strict and diagnostics["audit"]["warnings"]:
            raise ValueError("Figure preflight failed: " + " | ".join(diagnostics["audit"]["warnings"]))
    collected = []
    try:
        for name, target in images.items():
            fmt = target.suffix[1:]
            source = _temporary(base.parent, target.suffix)
            staged.append(source)
            metadata = {"pdf": {"CreationDate": None, "ModDate": None}, "svg": {"Date": None}}
            kwargs = {"metadata": metadata[fmt]} if fmt in metadata else {}
            alpha = True if name == "transparent_png" else transparent
            with warnings.catch_warnings(record=True) as caught, mpl.rc_context({"savefig.bbox": None}):
                warnings.simplefilter("always")
                fig.savefig(source, format=fmt, dpi=dpi, transparent=alpha, **kwargs)
            collected.extend(str(item.message) for item in caught)
            if strict or report:
                width, height = fig.get_size_inches() * 25.4
                record = validator.validate_exports([source], width_mm=width, height_mm=height, dpi=dpi)[0]
                record.update(file=target.name, transparent=alpha)
                with source.open("rb") as handle:
                    record["sha256"] = hashlib.file_digest(handle, "sha256").hexdigest()
                if strict and record["errors"]:
                    raise ValueError(f"{target}: " + " | ".join(record["errors"]))
                records.append(record)
        diagnostics["render_warnings"] = list(dict.fromkeys(collected))
        for message in diagnostics["render_warnings"]:
            if strict:
                raise ValueError(f"Render warning: {message}")
            warnings.warn(message, UserWarning, stacklevel=2)
        if report:
            source = _temporary(base.parent, ".json")
            staged.append(source)
            inputs = []
            for path in sorted(protected):
                if path.is_file():
                    with path.open("rb") as handle:
                        inputs.append(dict(name=path.name, sha256=hashlib.file_digest(handle, "sha256").hexdigest()))
            diagnostics.update(preferences=settings, resolved_fonts=helpers.resolved_fonts(), dpi=dpi,
                               actual_colors=mpl.rcParams["axes.prop_cycle"].by_key().get("color", []),
                               files=records, protected_inputs=inputs, matplotlib=mpl.__version__)
            source.write_text(json.dumps(diagnostics, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                              encoding="utf-8")
        _publish_batch(staged, targets, overwrite)
    finally:
        for source in staged:
            source.unlink(missing_ok=True)
    return images


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path, help="Trusted Python file defining build_figure()")
    parser.add_argument("destination", type=Path, help="Output path without an extension")
    parser.add_argument("--format", dest="formats", choices=sorted(FORMATS), action="append")
    parser.add_argument("--dpi", type=int, help="Override style resolution (default 600)")
    parser.add_argument("--transparent", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--protect", type=Path, action="append", default=[])
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--also-transparent-png", action=argparse.BooleanOptionalAction, default=None,
                        help="Write an additional _transparent.png alongside the normal output")
    parser.add_argument("--report", action="store_true", help="Include .plot.json with validation, input and output hashes")
    parser.add_argument("--strict", action="store_true", help="Fail before publishing if layout or file checks flag issues")
    parser.add_argument("--auto-layout", action="store_true", help="Try moving a covering legend or rotating crowded ticks")
    helpers, _ = _helpers()
    if __package__:
        # A builder imported as a file can use the same ContextVars as this package entry point.
        sys.modules.setdefault("plot_utils", helpers)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    helpers.add_style_arguments(parser)
    args = parser.parse_args()
    import matplotlib

    matplotlib.use("Agg")

    builder = args.script.resolve()
    sys.path.insert(0, str(builder.parent))
    try:
        with helpers.publication_style(args.preset, style_override=args.style_override, colors=args.colors,
                                       preferences=helpers.project_file(args), font_fallback=args.font_fallback):
            namespace = runpy.run_path(str(builder), run_name="_scientific_figure_")
            build = namespace.get("build_figure")
            if not callable(build):
                parser.error("Trusted figure script must define build_figure()")
            fig = build()
            settings = helpers.active_preferences()
            if (any(value is not None for value in (args.width_mm, args.height_mm, args.column))
                    or {"width_mm", "height_mm", "column"} & settings.keys()):
                width, height = fig.get_size_inches() * 25.4
                column = args.column or (settings.get("column") if args.width_mm is None else None)
                requested_width = args.width_mm if args.width_mm is not None else settings.get("width_mm", width)
                fig.set_size_inches(helpers.figure_size(
                    column, width_mm=None if column else requested_width,
                    height_mm=args.height_mm if args.height_mm is not None else settings.get("height_mm", height),
                ))
            paths = export_figure(fig, args.destination, formats=args.formats,
                                  dpi=args.dpi, transparent=args.transparent,
                                  protected_sources=args.protect, overwrite=args.overwrite,
                                  also_transparent_png=args.also_transparent_png, report=args.report,
                                  strict=args.strict, auto_layout=args.auto_layout)
    finally:
        sys.path.remove(str(builder.parent))
    if args.report:
        print(args.destination.with_suffix(".plot.json"))
    for path in paths.values():
        print(path)


if __name__ == "__main__":
    main()
