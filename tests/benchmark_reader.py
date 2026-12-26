"""Compare native and representation-based cardinality counts on a synthetic flat table."""

import argparse
import gc
import json
import sys
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills" if (ROOT / "skills/scientific-plotting").is_dir() else ROOT) / "scientific-plotting"
sys.path.insert(0, str(SKILL / "scripts"))

from inspect_data import _distinct, profile_table, read_tables, sha256_file


def benchmark(fn):
    times = []
    for _ in range(4):
        gc.collect()
        start = perf_counter()
        value = fn()
        times.append(perf_counter() - start)
    return value, round(median(times[1:]), 5)


def run(rows, parent):
    if rows < 1:
        raise ValueError("Rows must be positive")
    path = parent / f"synthetic_benchmark_{uuid4().hex}.csv"
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf-8", newline="") as stream:
        stream.write("run,ordinal,voltage_V,current_mA\n")
        for i in range(rows):
            stream.write(f"A{i//1000:03d},{i},{(i%1000)*.001:.3f},{(i-3)*.000126:.6f}\n")
    digest = sha256_file(path)
    frame, read_sec = benchmark(lambda: read_tables(path, header="present")[0]["table"])
    profile, profile_sec = benchmark(lambda: profile_table(frame))
    slow, old_sec = benchmark(lambda: [s.dropna().map(repr).nunique() for _, s in frame.items()])
    native, new_sec = benchmark(lambda: [_distinct(s.dropna()) for _, s in frame.items()])
    if native != slow or [field["distinct_observed"] for field in profile["fields"]] != native:
        raise AssertionError("Native counts differ on the flat table")
    reference = pd.read_csv(path, float_precision="round_trip", dtype={"run": "string"})
    pd.testing.assert_frame_equal(frame, reference, check_dtype=False, check_exact=True)
    if sha256_file(path) != digest:
        raise AssertionError("The generated source changed")
    result = dict(data_status="synthetic", rows=rows, columns=4, bytes=path.stat().st_size,
                  numpy=np.__version__, pandas=pd.__version__, native_counts=native, input_unchanged=True,
                  median_seconds_after_one_warmup=dict(read=read_sec, profile=profile_sec,
                                                       repr_count=old_sec, native_count=new_sec))
    path.unlink()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=100000)
    parser.add_argument("--scratch", type=Path, default=ROOT / ".test-scratch")
    args = parser.parse_args()
    print(json.dumps(run(args.rows, args.scratch), indent=2))
