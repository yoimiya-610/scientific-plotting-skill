"""Export a Matplotlib figure at its authored physical dimensions."""

import argparse
import errno
import math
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


def export_figure(fig, destination, *, formats=("png", "pdf", "svg"), dpi=None, transparent=None,
                  protected_sources=(), overwrite=False):
    """Render every requested format before publishing files to the destination."""
    import matplotlib as mpl

    if dpi is None:
        if __package__:
            from .plot_utils import export_dpi
        else:
            from plot_utils import export_dpi
        dpi = export_dpi(fig)
    base = Path(destination)
    if isinstance(formats, str):
        formats = [formats]
    selected = tuple(dict.fromkeys(fmt.lower() for fmt in formats))
    if base.suffix or not selected or set(selected) - FORMATS or not math.isfinite(dpi) or dpi <= 0:
        raise ValueError("Use an extensionless destination, supported formats, and positive DPI")
    targets = [base.with_suffix(f".{fmt}") for fmt in selected]
    protected = {Path(path).resolve() for path in protected_sources}
    for target in targets:
        if target.resolve() in protected:
            raise ValueError(f"Output would replace an input file: {target}")
        if target.is_symlink() or (target.exists() and (not overwrite or not target.is_file())):
            raise FileExistsError(target)

    base.parent.mkdir(parents=True, exist_ok=True)
    staged = []
    try:
        for fmt in selected:
            descriptor, filepath = mkstemp(dir=base.parent, prefix=".figure-", suffix=f".{fmt}")
            source = Path(filepath)
            staged.append(source)
            os.close(descriptor)
            metadata = {"pdf": {"CreationDate": None, "ModDate": None}, "svg": {"Date": None}}
            kwargs = {"metadata": metadata[fmt]} if fmt in metadata else {}
            with mpl.rc_context({"savefig.bbox": None}):
                fig.savefig(source, format=fmt, dpi=dpi, transparent=transparent, **kwargs)
        for source, target in zip(staged, targets):
            if overwrite:
                source.replace(target)
            else:
                _publish_new(source, target)
    finally:
        for source in staged:
            source.unlink(missing_ok=True)
    return dict(zip(selected, targets))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path, help="Trusted Python file defining build_figure()")
    parser.add_argument("destination", type=Path, help="Output path without an extension")
    parser.add_argument("--format", dest="formats", choices=sorted(FORMATS), action="append")
    parser.add_argument("--dpi", type=int, help="Override style resolution (default 600)")
    parser.add_argument("--transparent", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--protect", type=Path, action="append", default=[])
    parser.add_argument("--overwrite", action="store_true")
    # Also expose the bundled helpers to trusted builders when called via python -m.
    if __package__:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    from plot_utils import add_style_arguments, figure_size, publication_style

    add_style_arguments(parser)
    args = parser.parse_args()
    import matplotlib

    matplotlib.use("Agg")

    builder = args.script.resolve()
    sys.path.insert(0, str(builder.parent))
    try:
        with publication_style(args.preset, style_override=args.style_override, colors=args.colors):
            namespace = runpy.run_path(str(builder), run_name="_scientific_figure_")
            build = namespace.get("build_figure")
            if not callable(build):
                parser.error("Trusted figure script must define build_figure()")
            fig = build()
            if any(value is not None for value in (args.width_mm, args.height_mm, args.column)):
                width, height = fig.get_size_inches() * 25.4
                fig.set_size_inches(figure_size(
                    args.column,
                    width_mm=args.width_mm if args.width_mm is not None or args.column else width,
                    height_mm=args.height_mm if args.height_mm is not None else height,
                ))
            paths = export_figure(fig, args.destination, formats=args.formats or ("png", "pdf", "svg"),
                                  dpi=args.dpi, transparent=args.transparent,
                                  protected_sources=args.protect, overwrite=args.overwrite)
    finally:
        sys.path.remove(str(builder.parent))
    for path in paths.values():
        print(path)


if __name__ == "__main__":
    main()
