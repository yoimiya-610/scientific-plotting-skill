"""Loss-aware table readers shared by the CLI and standalone plotting scripts."""

import csv
import json
import re
from contextlib import contextmanager
from itertools import chain
from pathlib import Path

import numpy as np
import pandas as pd

TEXT_EXTENSIONS = {".csv", ".tsv", ".txt", ".dat"}
SUPPORTED = TEXT_EXTENSIONS | {".xlsx", ".xls", ".json", ".xml", ".mat", ".h5", ".hdf5", ".npy"}


def _encoding(path, encoding):
    if encoding:
        return encoding
    with path.open("rb") as handle:
        raw = handle.read(4096)
    if raw.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return "utf-32"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if b"\x00" in raw:
        raise ValueError("Possible binary or BOM-less UTF-16/32 file. Specify --encoding or use a format reader.")
    return "utf-8-sig"


def _guess_delimiter(sample, suffix):
    try:
        return csv.Sniffer().sniff(sample, delimiters=",\t;|").delimiter
    except csv.Error:
        if suffix == ".csv":
            return ","
        if suffix == ".tsv":
            return "\t"
        first_line = sample.splitlines()[0]
        for delimiter in ("\t", ";", ",", "|"):
            if delimiter in first_line:
                return delimiter
        return "whitespace" if len(first_line.split()) > 1 else ","


def _numeric_text(value):
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def _has_header(first_row, header):
    if header not in {"auto", "present", "absent"}:
        raise ValueError("Header must be auto, present, or absent")
    nonempty = [value for value in first_row if not pd.isna(value) and str(value).strip()]
    guessed_absent = bool(nonempty) and all(_numeric_text(value) for value in nonempty)
    return header == "present" or (header == "auto" and not guessed_absent)


def _names(first, present):
    if not present:
        return [f"column_{i + 1}" for i in range(len(first))]
    base = [str(v) if v is not None and str(v).strip() else f"Unnamed: {i}" for i, v in enumerate(first)]
    reserved = set(base)
    used = set()
    result = []
    for label in base:
        name = label
        suffix = 0
        while name in used:
            suffix += 1
            name = f"{label}.{suffix}"
            if name in reserved:
                name = label
        result.append(name)
        used.add(name)
    return result


def _text_set(text_columns):
    if isinstance(text_columns, str):
        return {text_columns}
    return set(text_columns or ())


def _check_names(requested, columns):
    unknown = requested - set(columns)
    if unknown:
        raise ValueError(f"Unknown text column(s): {sorted(unknown)}. Check the header or select a sheet.")


def _skip_lines(handle, count):
    for _ in range(count):
        if not handle.readline():
            break


def _scan_text(path, *, encoding, delimiter, header, skiprows, text_columns, decimal):
    """Scan logical records once for width and lexical hazards, using bounded storage."""
    encoding = _encoding(path, encoding)
    if decimal not in {".", ","}:
        raise ValueError("decimal must be '.' or ','")
    with path.open(encoding=encoding, newline="") as handle:
        _skip_lines(handle, skiprows)
        leading = 0
        for line in handle:
            if line.strip():
                break
            leading += 1
        else:
            raise ValueError("No text records after skipping the preamble")
        sample = (line + handle.read(65536))[:65536]
        delimiter = "\t" if delimiter in {"tab", r"\t"} else delimiter
        delimiter = delimiter or _guess_delimiter(sample, path.suffix.lower())
        if delimiter != "whitespace" and len(delimiter) != 1:
            raise ValueError("Specify one delimiter character, tab, or whitespace")
        handle.seek(0)
        _skip_lines(handle, skiprows + leading)
        if delimiter == "whitespace":
            rows = (line.split() for line in handle)
        else:
            rows = csv.reader(handle, delimiter=delimiter, strict=True)
        first = next(rows)
        test = [v.replace(",", ".") for v in first] if decimal == "," else first
        present = _has_header(test, header)
        names = _names(first, present)
        requested = _text_set(text_columns)
        _check_names(requested, names)
        reasons = {n: "requested" for n in requested}
        for index, row in enumerate(rows if present else chain([first], rows), 1):
            if row and len(row) != len(first):
                raise ValueError(f"Ragged record {index} ({len(row)} fields, expected {len(first)}). "
                                 "Check delimiter and preamble.")
            for name, raw in zip(names, row):
                if "\x00" in raw:
                    raise ValueError(f"NUL character in record {index}. Check the file encoding.")
                if not raw or name in reasons:
                    continue
                token = raw.strip()
                if token.lstrip("+-").startswith("0") and re.fullmatch(r"[+-]?0[0-9]+", token):
                    reasons[name] = "leading zero in integer token"
                elif token.lower() in {"true", "false"}:
                    reasons[name] = "boolean-like label"
    notes = []
    if header == "auto":
        notes.append("Header estimated from the first record. Override for mixed headerless data or numeric titles.")
    if present and names != first:
        notes.append("Blank or duplicate column names were disambiguated. Check original_first_record.")
    if leading:
        notes.append(f"Skipped {leading} empty opening line(s). Internal empty rows are retained.")
    info = dict(encoding=encoding, delimiter=delimiter, decimal=decimal,
                header="present" if present else "absent", skiprows=skiprows,
                leading_blank_lines_before_header=leading, original_first_record=first,
                columns=names, text_columns=reasons, float_precision="round_trip", notes=notes)
    return info


def _native_numeric(frame):
    """Retain nullable integers when needed, use native numeric arrays for plotting otherwise."""
    for name, series in frame.items():
        if isinstance(series.dtype, pd.Float64Dtype):
            frame[name] = series.to_numpy(dtype=float, na_value=np.nan)
        elif isinstance(series.dtype, (pd.Int64Dtype, pd.UInt64Dtype)) and not series.isna().any():
            frame[name] = series.to_numpy(dtype=series.dtype.numpy_dtype)
    return frame


@contextmanager
def text_reader(path, *, encoding=None, delimiter=None, header="auto", skiprows=0,
                text_columns=(), decimal=".", chunk_size=None):
    if skiprows < 0:
        raise ValueError("--skiprows must be nonnegative")
    info = _scan_text(path, encoding=encoding, delimiter=delimiter, header=header, skiprows=skiprows,
                      text_columns=text_columns, decimal=decimal)
    separator = info["delimiter"]
    with path.open(encoding=info["encoding"], newline="") as handle:
        _skip_lines(handle, skiprows + info["leading_blank_lines_before_header"])
        with pd.read_csv(
            handle, sep=r"\s+" if separator == "whitespace" else separator,
            header=0 if info["header"] == "present" else None, names=info["columns"],
            skip_blank_lines=False, keep_default_na=False, na_values=[""],
            dtype_backend="numpy_nullable", dtype={k: "string" for k in info["text_columns"]},
            decimal=decimal, float_precision="round_trip", iterator=True, chunksize=chunk_size,
        ) as reader:
            yield reader, info


def _typed_column(values, as_text=False):
    """Construct a column without first coercing nullable integer data to binary64."""
    raw = list(values)
    if as_text:
        return pd.array(raw, dtype="string")
    filled = [v for v in raw if v is not None]
    if not filled:
        return np.full(len(raw), np.nan)
    if all(type(v) is int for v in filled):
        lo, hi = min(filled), max(filled)
        if -(2 ** 63) <= lo and hi < 2 ** 63:
            if len(raw) == len(filled):
                return np.asarray(raw, dtype=np.int64)
            return pd.array(raw, dtype="Int64")
        if 0 <= lo and hi < 2 ** 64:
            return pd.array(raw, dtype="UInt64")
    elif all(type(v) in (int, float) for v in filled):
        if all(type(v) is float or abs(v) <= 2 ** 53 for v in filled):
            return np.asarray(raw, dtype=float)
    # Keep mixed text/numbers and very large integers intact.
    return pd.Series(raw, dtype=object)


def _record_frame(columns, text_columns):
    names = _text_set(text_columns)
    frame = pd.DataFrame({name: _typed_column(col, name in names) for name, col in columns.items()})
    for name, series in frame.items():
        if series.dtype == object and any(isinstance(v, str) and re.fullmatch(r"[+-]?0[0-9]+", v.strip())
                                          for v in series):
            names.add(name)
    frame.attrs["protected_text"] = sorted(names.intersection(frame.columns))
    return frame


def _unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Duplicate JSON key {name!r}. Resolve the conflicting fields at the source.")
        result[name] = value
    return result


def _json_table(path, encoding, json_key, text_columns):
    encoding = _encoding(path, encoding)
    with path.open(encoding=encoding) as stream:
        value = json.load(stream, object_pairs_hook=_unique_object)
    if json_key is not None:
        if not isinstance(value, dict):
            raise ValueError("--json-key needs a JSON object at the top level")
        value = value[json_key]
    if isinstance(value, list) and all(isinstance(row, dict) for row in value):
        keys = dict.fromkeys(k for row in value for k in row)
        cols = {name: [row.get(name) for row in value] for name in keys}
    elif isinstance(value, dict) and value and all(isinstance(column, list) for column in value.values()):
        cols = value
        if len({len(col) for col in cols.values()}) > 1:
            raise ValueError("JSON arrays must be the same length")
    else:
        raise ValueError("Expected record objects or an object of column arrays. Check --json-key.")
    _check_names(_text_set(text_columns), cols)
    frame = _record_frame(cols, text_columns)
    if isinstance(value, list) and not cols:
        frame = pd.DataFrame(index=range(len(value)))
    return {json_key or "records": frame}, dict(encoding=encoding, json_key=json_key,
                                               text_columns=sorted(_text_set(text_columns)))


def _xlsx_rows(sheet, cache, skiprows, issues):
    """Keep formula rows even when the workbook contains no cached result."""
    rows = sheet.iter_rows(min_row=skiprows + 1)
    cached = cache.iter_rows(min_row=skiprows + 1)
    last = width = 0
    records = []
    for number, (row, values) in enumerate(zip(rows, cached), skiprows + 1):
        record = []
        for idx, (cell, cached_cell) in enumerate(zip(row, values), 1):
            value = cell.value
            if value is not None:
                last = number - skiprows
                width = max(width, idx)
            if cell.data_type == "f":
                value = cached_cell.value
                state = "uncached_formula" if value is None else "cached_formula"
                issues.append({"cell": cell.coordinate, "kind": state})
            if cell.data_type == "e" or cached_cell.data_type == "e":
                issues.append({"cell": cell.coordinate, "kind": "error", "code": str(value)})
                value = None
            elif type(value) in (int, float) and re.fullmatch("00+", cell.number_format or ""):
                issues.append({"cell": cell.coordinate, "kind": "display_padding", "format": cell.number_format})
            record.append(value if value != "" else None)
        records.append(record)
    records = [row[:width] for row in records[:last]]
    return records


def _excel_table(path, *, sheet, skiprows, header, text_columns):
    from contextlib import ExitStack
    from collections import Counter
    from openpyxl.utils import get_column_letter

    tables, headers, details = {}, {}, {}
    notes = ["Header estimated per sheet. Override for numeric titles or headerless mixed data."] if header == "auto" else []
    requested = _text_set(text_columns)
    seen = set()
    with ExitStack() as stack:
        legacy = path.suffix.lower() == ".xls"
        if legacy:
            book = stack.enter_context(pd.ExcelFile(path, engine="xlrd"))
            sheets = book.sheet_names
            notes.append("XLS uses stored results. Formula and cache diagnostics are available only for XLSX.")
        else:
            from openpyxl import load_workbook
            book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
            stack.callback(book.close)
            cache = load_workbook(path, read_only=True, data_only=True, keep_links=False)
            stack.callback(cache.close)
            sheets = [s.title for s in book.worksheets]
        names = sheets if sheet is None else [sheet]
        for name in names:
            if name not in sheets:
                raise ValueError(f"Unknown worksheet {name!r}")
            issues = []
            if legacy:
                legacy_frame = book.parse(name, skiprows=skiprows, dtype=object, header=None,
                                          keep_default_na=False, na_values=[""])
                rows = legacy_frame.where(legacy_frame.notna(), None).values.tolist()
            else:
                rows = _xlsx_rows(book[name], cache[name], skiprows, issues)
            first = rows[0] if rows else []
            present = bool(first) and _has_header(first, header)
            columns = _names(first, present)
            if present and [str(item) if item is not None else "" for item in first] != columns:
                notes.append(f"{name}: blank or duplicate headers, see original_first_record and columns.")
            data = rows[1:] if present else rows
            if issues:
                notes.append(f"{name}: check formula caches, error codes or number formats before plotting.")
            seen.update(columns)
            values = {k: [r[j] for r in data] for j, k in enumerate(columns)}
            tables[name] = _record_frame(values, requested)
            headers[name] = "empty" if not first else ("present" if present else "absent")
            separated = {item["cell"] for item in issues if item["kind"] in {"uncached_formula", "error"}}
            empty = 0
            examples = []
            for i, row in enumerate(data, skiprows + 1 + int(present)):
                for j, value in enumerate(row, 1):
                    if value is None:
                        coordinate = f"{get_column_letter(j)}{i}"
                        if coordinate not in separated:
                            empty += 1
                            if len(examples) < 25:
                                examples.append(coordinate)
            details[name] = dict(original_first_record=[None if v is None else str(v) for v in first],
                                 columns=columns, first_data_row=skiprows + 1 + int(present),
                                 cell_counts=dict(Counter(c["kind"] for c in issues)),
                                 cells=issues, blank_count=empty, blank_examples=examples)
    _check_names(requested, seen)
    return tables, dict(sheets=names, headers=headers, skiprows=skiprows, notes=notes, worksheets=details,
                        text_columns=sorted(requested))


def _array_table(value):
    array = np.asarray(value)
    if array.dtype.names and array.ndim == 1:
        return pd.DataFrame.from_records(array)
    if array.ndim not in (1, 2) or array.dtype.names or array.dtype.hasobject:
        raise ValueError(f"Array shape {array.shape} and dtype {array.dtype} require a project-specific reader")
    count = 1 if array.ndim == 1 else array.shape[1]
    return pd.DataFrame(array, columns=[f"column_{i + 1}" for i in range(count)])


def _array_source(path, dataset, row_start, row_count):
    stop = row_start + row_count if row_count is not None else None
    window = slice(row_start, stop)
    def describe_window(array):
        return {"shape": list(array.shape), "row_start": row_start, "row_count": row_count,
                "partial": bool(row_start or row_count is not None)}

    suffix = path.suffix.lower()
    if suffix == ".npy":
        sliced = bool(row_start or row_count is not None)
        data = np.load(path, allow_pickle=False, mmap_mode="r" if sliced else None)
        return {"array": _array_table(data[window] if sliced else data)}, {"allow_pickle": False, **describe_window(data)}
    if suffix == ".mat":
        import h5py
        if h5py.is_hdf5(path):
            raise ValueError("MAT v7.3/HDF5 container: confirm dimensions and MATLAB references before using an HDF5 reader.")
        if row_start or row_count is not None:
            raise ValueError("Row slicing is supported only for NPY and HDF5 datasets.")
        from scipy.io import loadmat, whosmat

        if not dataset:
            return {}, {"available_datasets": [
                {"name": name, "shape": shape, "type": dtype} for name, shape, dtype in whosmat(path)
            ], "notes": ["Select a variable with --dataset. Read MATLAB v7.3 containers as HDF5 where the dataset semantics are known."]}
        return {dataset: _array_table(loadmat(path, variable_names=[dataset])[dataset])}, {"dataset": dataset}
    import h5py

    with h5py.File(path, "r") as handle:
        if dataset:
            # Resolve only hard links inside the supplied file.
            node = handle
            for part in dataset.strip("/").split("/"):
                if not isinstance(node, h5py.Group) or not isinstance(node.get(part, getlink=True), h5py.HardLink):
                    raise ValueError("HDF5 --dataset must resolve through internal hard links")
                node = node[part]
            if not isinstance(node, h5py.Dataset) or node.is_virtual or node.external:
                raise ValueError("Select a regular internal HDF5 dataset")
            if node.ndim not in (1, 2):
                raise ValueError(f"Expected a one- or two-dimensional HDF5 dataset, got {node.shape}")
            return {dataset: _array_table(node[window])}, {"dataset": dataset, **describe_window(node)}
        if row_start or row_count is not None:
            raise ValueError("Select an HDF5 --dataset to slice rows.")
        entries = []

        def describe(name, item):
            if isinstance(item, h5py.Dataset):
                entries.append({"name": name, "shape": item.shape, "dtype": str(item.dtype)})

        handle.visititems(describe)
    return {}, {"available_datasets": entries, "notes": ["Select a dataset with --dataset."]}


def _xml_table(path, row_tag):
    from defusedxml.ElementTree import parse

    root = parse(path, forbid_dtd=True).getroot()
    rows = [node for node in root.iter() if node.tag == row_tag] if row_tag else list(root)
    records = []
    for row in rows:
        record = {}
        for cell in row:
            if len(cell) or cell.tag in record:
                raise ValueError("XML needs one level of unique leaf fields per row")
            record[cell.tag] = cell.text
        if not record or row.attrib or any(cell.attrib for cell in row):
            raise ValueError("Unsupported XML row schema. Specify a row tag or use a project-specific parser.")
        records.append(record)
    if not records:
        raise ValueError("No XML rows found")
    return {row_tag or "records": pd.DataFrame(records)}, {"row_tag": row_tag}


def read_tables(path, *, encoding=None, delimiter=None, header="auto", skiprows=0,
                sheet=None, dataset=None, json_key=None, xml_row_tag=None, text_columns=(),
                decimal=".", row_start=0, row_count=None):
    """Return tables in file order and diagnostics. No transformations of scientific quantities."""
    path = Path(path)
    suffix = path.suffix.lower()
    if skiprows < 0 or row_start < 0 or (row_count is not None and row_count < 1):
        raise ValueError("Skip/start must be nonnegative and row count must be positive")
    if (row_start or row_count is not None) and suffix not in {".npy", ".h5", ".hdf5", ".mat"}:
        raise ValueError("Use row ranges for HDF5/NPY. Use --chunk-size to inspect delimited files.")
    if suffix in TEXT_EXTENSIONS:
        with text_reader(path, encoding=encoding, delimiter=delimiter, header=header, skiprows=skiprows,
                         text_columns=text_columns, decimal=decimal) as (reader, info):
            frame = _native_numeric(reader.read())
            frame.attrs["protected_text"] = list(info["text_columns"])
            return {"table": frame}, info
    if suffix in {".xlsx", ".xls"}:
        return _excel_table(path, sheet=sheet, skiprows=skiprows, header=header, text_columns=text_columns)
    if suffix == ".json":
        return _json_table(path, encoding, json_key, text_columns)
    if suffix == ".xml":
        return _xml_table(path, xml_row_tag)
    if suffix in {".mat", ".h5", ".hdf5", ".npy"}:
        return _array_source(path, dataset, row_start, row_count)
    raise ValueError(f"Unsupported extension {suffix!r}; check file format and instrument schema")
