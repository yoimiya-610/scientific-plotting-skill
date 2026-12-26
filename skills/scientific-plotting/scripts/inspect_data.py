"""Inspect scientific data without editing input files. Emit one JSON result per file."""

import argparse
import codecs
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from .table_io import SUPPORTED, TEXT_EXTENSIONS, read_tables, text_reader
else:
    from table_io import SUPPORTED, TEXT_EXTENSIONS, read_tables, text_reader


def sha256_file(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _distinct(series):
    """Fast native counts for homogeneous scalars. Preserve identity of mixed/nested records."""
    if series.dtype == object and pd.api.types.infer_dtype(series, skipna=True) not in {"string", "bytes", "integer"}:
        return int(series.map(repr).nunique())
    return int(series.nunique(dropna=True))


def _number(value):
    if isinstance(value, (int, np.integer)):
        return int(value)
    return float(value)


def _add_extrema(result, low, high):
    for name, raw in (("min", low), ("max", high)):
        value = _number(raw)
        result[name] = value
        if isinstance(value, int) and abs(value) >= 2 ** 53:
            result[name + "_exact"] = str(value)


def _midpoint(values):
    """Median of finite values without summing two near-limit floating point numbers."""
    mid = len(values) // 2
    left = (len(values) - 1) // 2
    order = np.partition(values, [left, mid])
    a, b = _number(order[left]), _number(order[mid])
    if a == b:
        return a
    if isinstance(a, int) and isinstance(b, int):
        total = a + b
        if total % 2 == 0:
            return total // 2
        if abs(total) >= 2 ** 53:
            return ("-" if total < 0 else "") + str(abs(total) // 2) + ".5"
    summed = a + b
    return summed * 0.5 if math.isfinite(summed) else a * 0.5 + b * 0.5


def _numeric(series, present, result, offset=0):
    """Return finite observations and their order, leaving censored and missing data untouched."""
    if (present.empty or pd.api.types.is_bool_dtype(present) or pd.api.types.is_complex_dtype(present)
            or pd.api.types.is_datetime64_any_dtype(present) or pd.api.types.is_timedelta64_dtype(present)):
        return None
    if pd.api.types.is_numeric_dtype(present):
        values = present.to_numpy()
    else:
        # Use Python float conversion for mixed textual data to avoid rounding small decimal tokens to zero.
        def parse(token):
            try:
                return float(token)
            except (ValueError, TypeError, OverflowError):
                return np.nan

        values = np.fromiter((parse(v) for v in present), dtype=float, count=len(present))
        rejected = np.isnan(values)
        if rejected.any():
            bad = np.flatnonzero(rejected)
            rows = np.flatnonzero(series.notna().to_numpy())[bad[:5]]
            result["non_numeric_observed"] = len(bad)
            result["examples"] = list(dict.fromkeys(str(present.iloc[k])[:100] for k in bad[:5]))
            result["non_numeric_rows"] = [offset + int(row) + 1 for row in rows]
    accepted = ~np.isnan(values)
    finite = np.isfinite(values)
    result["numeric_observed"] = int(accepted.sum())
    result["nonfinite"] = int((accepted & ~finite).sum())
    if result["nonfinite"]:
        indexes = np.flatnonzero(accepted & ~finite)[:5]
        result["nonfinite_rows"] = [offset + int(row) + 1 for row in np.flatnonzero(series.notna())[indexes]]
    return values[finite]


def _profile_column(series, *, protected_text=False):
    present = series.dropna()
    result = {"dtype": str(series.dtype), "missing": int(series.isna().sum()), "distinct_observed": _distinct(present)}
    if protected_text:
        result["role"] = "text"
        result["examples"] = [str(v)[:100] for v in present.unique()[:5]]
        return result
    finite = _numeric(series, present, result)
    if finite is None or not finite.size:
        return result
    _add_extrema(result, finite.min(), finite.max())
    result["median"] = _midpoint(finite)
    result["monotonic_non_decreasing"] = bool(np.all(finite[:-1] <= finite[1:]))
    result["monotonic_non_increasing"] = bool(np.all(finite[:-1] >= finite[1:]))
    if finite.size >= 4:
        # Shift a narrow range of large integers to an exactly representable scale before quantiles.
        sample = finite
        if np.issubdtype(finite.dtype, np.integer) and int(finite.max()) - int(finite.min()) < 2 ** 53:
            sample = finite - finite.min()
        with np.errstate(invalid="ignore", over="ignore"):
            q1, q3 = np.quantile(sample, [0.25, 0.75])
            spread = q3 - q1
            if np.isfinite(spread) and spread > 0:
                outside = (sample < q1 - 1.5 * spread) | (sample > q3 + 1.5 * spread)
                result["iqr_1_5_candidates"] = int(outside.sum())
    return result


def profile_table(frame):
    try:
        duplicates = int(frame.duplicated().sum()) if frame.shape[1] else 0
    except TypeError:
        duplicates = None  # Nested/unhashable records require domain-aware comparison.
    protected = set(frame.attrs.get("protected_text", ()))
    return {
        "rows": len(frame), "columns": frame.shape[1], "duplicate_rows_after_first": duplicates,
        "fields": [
            {"name": str(name), **_profile_column(series, protected_text=name in protected)}
            for name, series in frame.items()
        ],
    }


def _update_chunk(state, series, offset):
    state["missing"] += int(series.isna().sum())
    if state.get("role") == "text":
        entries = [str(v)[:100] for v in series.dropna().unique()[:5]]
        state["examples"] = list(dict.fromkeys(state.get("examples", []) + entries))[:5]
        return
    part = {}
    values = _numeric(series, series.dropna(), part, offset)
    for field in ("non_numeric_observed", "numeric_observed", "nonfinite"):
        state[field] = state.get(field, 0) + part.get(field, 0)
    for field in ("non_numeric_rows", "nonfinite_rows", "examples"):
        if field in part:
            state[field] = (state.get(field, []) + part[field])[:5]
    if values is None or not values.size:
        return
    start = _number(values[0])
    previous = state.get("_previous", start)
    low, high = _number(values.min()), _number(values.max())
    _add_extrema(state, min(state.get("min", low), low), max(state.get("max", high), high))
    state["monotonic_non_decreasing"] = (state.get("monotonic_non_decreasing", True) and previous <= start
                                          and bool(np.all(values[:-1] <= values[1:])))
    state["monotonic_non_increasing"] = (state.get("monotonic_non_increasing", True) and previous >= start
                                          and bool(np.all(values[:-1] >= values[1:])))
    state["_previous"] = _number(values[-1])


def _stream_profile(path, chunk_size, options):
    if path.suffix.lower() not in TEXT_EXTENSIONS:
        raise ValueError("--chunk-size is for delimited files. Use --row-start and --row-count for HDF5/NPY.")
    if options.get("row_count") is not None or options.get("row_start"):
        raise ValueError("--chunk-size cannot be combined with an array row selection")
    keys = ("encoding", "delimiter", "header", "skiprows", "text_columns", "decimal")
    with text_reader(path, chunk_size=chunk_size, **{k: options[k] for k in keys if k in options}) as (reader, info):
        fields = [{"name": name, "missing": 0} for name in info["columns"]]
        for field in fields:
            if field["name"] in info["text_columns"]:
                field["role"] = "text"
        total = 0
        for chunk in reader:
            for state, (_, series) in zip(fields, chunk.items()):
                _update_chunk(state, series, total)
            total += len(chunk)
        for field in fields:
            field.pop("_previous", None)
        info.update(chunk_size=chunk_size, mode="streaming", sampled=False,
                    omitted=["duplicate_rows_after_first", "distinct_observed", "median", "iqr_1_5_candidates"])
        info["notes"].append("All rows scanned. Global counts of duplicates/distinct values and quantiles omitted. "
                             "Order checks compare successive finite values across chunks.")
    return info, {"table": dict(rows=total, columns=len(fields), fields=fields, duplicate_rows_after_first=None)}


def inspect_file(path, *, chunk_size=None, **options):
    """Isolate errors at the input boundary, including parser-specific and serialization failures."""
    record = {"path": str(path)}
    phase = "hash"
    try:
        record["path"] = str(path.resolve())
        record["sha256"] = sha256_file(path)
        phase = "read"
        if chunk_size is not None:
            parsing, profiles = _stream_profile(path, chunk_size, options)
        else:
            tables, parsing = read_tables(path, **options)
            phase = "profile"
            profiles = {name: profile_table(table) for name, table in tables.items()}
        phase = "serialize"
        result = {**record, "parsing": parsing, "tables": profiles}
        json.dumps(result, allow_nan=False)
        return result
    except Exception as error:
        # Reader backends have unrelated error hierarchies. Do not let one bad input hide valid files.
        record.update(error=str(error) or type(error).__name__, exception=type(error).__name__, stage=phase,
                      hint="Check parser options, column names and file integrity. No input was modified.")
        return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--encoding")
    parser.add_argument("--delimiter", help="One character, tab, or whitespace")
    parser.add_argument("--header", choices=("auto", "present", "absent"), default="auto")
    parser.add_argument("--skiprows", type=int, default=0)
    parser.add_argument("--sheet", help="Exact Excel sheet name. Default: all sheets.")
    parser.add_argument("--dataset", help="MAT variable or HDF5 dataset path")
    parser.add_argument("--json-key")
    parser.add_argument("--xml-row-tag")
    parser.add_argument("--text-column", dest="text_columns", action="append", default=[],
                        help="Keep a CSV, JSON or Excel column as text. Repeat for several columns.")
    parser.add_argument("--decimal", choices=(".", ","), default=".", help="Numeric decimal separator for text files")
    parser.add_argument("--row-start", type=int, default=0, help="Zero-based first HDF5/NPY row")
    parser.add_argument("--row-count", type=int, help="Read at most this many HDF5/NPY rows")
    parser.add_argument("--chunk-size", type=int, help="Inspect all delimited rows with bounded chunks, omit quantiles")
    options = vars(parser.parse_args())
    files = options.pop("files")
    try:
        if options["encoding"]:
            codecs.lookup(options["encoding"])
        if options["chunk_size"] is not None and options["chunk_size"] < 1:
            raise ValueError("--chunk-size must be positive")
    except (LookupError, ValueError) as error:
        print(json.dumps({"files": [], "stage": "options", "error": str(error)}))
        return 1
    results = [inspect_file(path, **options) for path in files]
    print(json.dumps({"files": results}, indent=2, allow_nan=False))
    return int(any("error" in row for row in results))


if __name__ == "__main__":
    sys.exit(main())
