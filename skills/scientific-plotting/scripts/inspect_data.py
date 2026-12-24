"""Read raw research tables and describe their structure without editing them."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import numpy as np
import pandas as pd


TEXT_EXTENSIONS = {".csv", ".tsv", ".txt", ".dat"}
SUPPORTED = TEXT_EXTENSIONS | {".xlsx", ".xls", ".json", ".xml", ".mat", ".h5", ".hdf5", ".npy"}


def sha256_file(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _decode(path, encoding):
    raw = path.read_bytes()
    if encoding is None:
        if raw.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
            encoding = "utf-32"
        elif raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            encoding = "utf-16"
        elif b"\x00" in raw[:4096]:
            raise ValueError("Possible binary or BOM-less UTF-16/32 file. Specify --encoding or use a format reader.")
        else:
            encoding = "utf-8-sig"
    return raw.decode(encoding), encoding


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


def _text_table(path, *, encoding=None, delimiter=None, header="auto", skiprows=0):
    content, encoding = _decode(path, encoding)
    if skiprows < 0:
        raise ValueError("--skiprows must be nonnegative")
    content = "".join(content.splitlines(keepends=True)[skiprows:])
    if not content.strip():
        raise ValueError("No text records after skipping the preamble")
    sample = content.lstrip("\r\n")
    delimiter = "\t" if delimiter in {"tab", r"\t"} else delimiter
    delimiter = delimiter or _guess_delimiter(sample[:65536], path.suffix.lower())
    separator = r"\s+" if delimiter == "whitespace" else delimiter
    if delimiter != "whitespace" and len(delimiter) != 1:
        raise ValueError("Specify one delimiter character, tab, or whitespace")
    first_row = sample.splitlines()[0].split() if delimiter == "whitespace" else next(csv.reader(io.StringIO(sample), delimiter=delimiter))
    has_header = _has_header(first_row, header)
    leading_blank_lines = 0
    if has_header:
        leading_blank_lines = content[:len(content) - len(sample)].count("\n")
        content = sample
    # Check record widths before pandas can infer an implicit index or truncate a field.
    if delimiter != "whitespace":
        for row in csv.reader(io.StringIO(content), delimiter=delimiter, strict=True):
            if row and len(row) != len(first_row):
                raise ValueError(f"Ragged record ({len(row)} fields, expected {len(first_row)}). Check delimiter and preamble.")
    else:
        for line in content.splitlines():
            if line.strip() and len(line.split()) != len(first_row):
                raise ValueError("Ragged whitespace-delimited records. Set the correct parser options.")
    frame = pd.read_csv(
        io.StringIO(content), sep=separator, header=0 if has_header else None,
        skip_blank_lines=False, keep_default_na=False, na_values=[""],
    )
    if not has_header:
        frame.columns = [f"column_{i + 1}" for i in range(frame.shape[1])]
    notes = []
    if header == "auto":
        notes.append("Header estimated from the first record. Override for mixed headerless data or numeric column titles.")
    if has_header and list(frame.columns) != first_row:
        notes.append("The parser assigned names to blank or duplicate column headers. Verify original column positions.")
    return {"table": frame}, {
        "encoding": encoding, "delimiter": delimiter, "header": "present" if has_header else "absent",
        "skiprows": skiprows, "leading_blank_lines_before_header": leading_blank_lines,
        "original_first_record": first_row, "notes": notes,
    }


def _array_table(value):
    array = np.asarray(value)
    if array.dtype.names and array.ndim == 1:
        return pd.DataFrame.from_records(array)
    if array.ndim not in (1, 2) or array.dtype.names or array.dtype.hasobject:
        raise ValueError(f"Array shape {array.shape} and dtype {array.dtype} require a project-specific reader")
    count = 1 if array.ndim == 1 else array.shape[1]
    return pd.DataFrame(array, columns=[f"column_{i + 1}" for i in range(count)])


def _array_source(path, dataset):
    suffix = path.suffix.lower()
    if suffix == ".npy":
        return {"array": _array_table(np.load(path, allow_pickle=False))}, {"allow_pickle": False}
    if suffix == ".mat":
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
            return {dataset: _array_table(node[...])}, {"dataset": dataset}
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
                sheet=None, dataset=None, json_key=None, xml_row_tag=None):
    """Return insertion-ordered tables and parser metadata. No science transformations."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in TEXT_EXTENSIONS:
        return _text_table(path, encoding=encoding, delimiter=delimiter, header=header, skiprows=skiprows)
    if suffix in {".xlsx", ".xls"}:
        if skiprows < 0:
            raise ValueError("--skiprows must be nonnegative")
        tables, headers = {}, {}
        with pd.ExcelFile(path, engine="openpyxl" if suffix == ".xlsx" else "xlrd") as workbook:
            names = workbook.sheet_names if sheet is None else [sheet]
            for name in names:
                kwargs = dict(skiprows=skiprows, keep_default_na=False, na_values=[""])
                preview = workbook.parse(name, header=None, nrows=1, dtype=object, **kwargs)
                first_row = [] if preview.empty else preview.iloc[0].tolist()
                present = _has_header(first_row, header)
                frame = workbook.parse(name, header=0 if present else None, **kwargs)
                if not present:
                    frame.columns = [f"column_{i + 1}" for i in range(frame.shape[1])]
                tables[name] = frame
                headers[name] = "empty" if not first_row else ("present" if present else "absent")
        notes = ["Header estimated per sheet. Override for numeric headers or mixed headerless records."] if header == "auto" else []
        return tables, {"sheets": names, "headers": headers, "skiprows": skiprows, "notes": notes}
    if suffix == ".json":
        contents, used_encoding = _decode(path, encoding)
        value = json.loads(contents)
        if json_key is not None:
            value = value[json_key]
        if isinstance(value, list) and all(isinstance(row, dict) for row in value):
            frame = pd.DataFrame.from_records(value)
        elif isinstance(value, dict) and value and all(isinstance(column, list) for column in value.values()):
            frame = pd.DataFrame(value)
        else:
            raise ValueError("Expected record objects or an object of column arrays. Select a known --json-key if needed.")
        return {json_key or "records": frame}, {"encoding": used_encoding, "json_key": json_key}
    if suffix == ".xml":
        return _xml_table(path, xml_row_tag)
    if suffix in {".mat", ".h5", ".hdf5", ".npy"}:
        return _array_source(path, dataset)
    raise ValueError(f"Unsupported extension {suffix!r}; check the file format and instrument schema")


def _profile_column(series):
    present = series.dropna()
    result = {"dtype": str(series.dtype), "missing": int(series.isna().sum())}
    if present.empty:
        return result
    # repr can represent nested JSON values without guessing how to flatten them.
    result["distinct_observed"] = int(present.map(repr).nunique())
    if pd.api.types.is_bool_dtype(present) or pd.api.types.is_complex_dtype(present) or pd.api.types.is_datetime64_any_dtype(present):
        return result
    numeric = pd.to_numeric(present, errors="coerce")
    parsed = numeric.notna()
    result["numeric_observed"] = int(parsed.sum())
    if not parsed.all():
        result["non_numeric_observed"] = int((~parsed).sum())
        result["examples"] = list(dict.fromkeys(str(value)[:100] for value in present.head(5)))
        return result
    values = numeric.to_numpy(dtype=float)
    finite = values[np.isfinite(values)]
    result["nonfinite"] = int(len(values) - len(finite))
    if finite.size:
        result.update(min=float(finite.min()), max=float(finite.max()), median=float(np.median(finite)))
        result["monotonic_non_decreasing"] = bool(np.all(finite[:-1] <= finite[1:]))
        result["monotonic_non_increasing"] = bool(np.all(finite[:-1] >= finite[1:]))
    if finite.size >= 4:
        q1, q3 = np.quantile(finite, [0.25, 0.75])
        spread = q3 - q1
        if np.isfinite(spread) and spread > 0:
            outside = (finite < q1 - 1.5 * spread) | (finite > q3 + 1.5 * spread)
            result["iqr_1_5_candidates"] = int(outside.sum())
    return result


def profile_table(frame):
    try:
        duplicates = int(frame.duplicated().sum()) if frame.shape[1] else 0
    except TypeError:
        duplicates = None  # Nested/unhashable records require domain-aware comparison.
    return {
        "rows": len(frame), "columns": frame.shape[1], "duplicate_rows_after_first": duplicates,
        "fields": [
            {"name": str(name), **_profile_column(series)} for name, series in frame.items()
        ],
    }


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
    options = vars(parser.parse_args())
    files = options.pop("files")
    results = []
    errors = []
    for path in files:
        record = {"path": str(path.resolve())}
        try:
            record["sha256"] = sha256_file(path)
            tables, parsing = read_tables(path, **options)
            record.update(parsing=parsing, tables={name: profile_table(table) for name, table in tables.items()})
        except (OSError, ValueError, KeyError, ImportError, RuntimeError, ParseError, csv.Error, BadZipFile) as error:
            record["error"] = str(error)
            errors.append(str(path))
        results.append(record)
    print(json.dumps({"files": results}, indent=2, allow_nan=False))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
