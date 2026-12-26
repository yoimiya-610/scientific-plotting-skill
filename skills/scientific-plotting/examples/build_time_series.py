"""Build the packaged synthetic time series, with or without the export CLI."""

import argparse
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import matplotlib

    matplotlib.use("Agg")

import matplotlib.pyplot as plt

from matplotlib.ticker import MaxNLocator

from inspect_data import read_tables
from plot_utils import active_preferences, figure_size


SOURCE = Path(__file__).with_name("synthetic_time_series.csv")


def build_figure():
    frame = read_tables(SOURCE, header="present")[0]["table"]
    fig, ax = plt.subplots(figsize=figure_size(), layout="constrained")
    ax.plot(frame["time_s"], frame["potential_v"], marker="o")
    if active_preferences().get("language", "").lower().startswith("zh"):
        ax.set(xlabel="时间 (s)", ylabel="电位 (V)")
    else:
        ax.set(xlabel="Time (s)", ylabel="Potential (V)")
    ax.yaxis.set_major_locator(MaxNLocator(5))
    return fig


if __name__ == "__main__":
    from export_figure import export_figure
    from plot_utils import publication_style

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="Output path without an extension")
    args = parser.parse_args()
    with publication_style():
        images = export_figure(build_figure(), args.destination, protected_sources=[SOURCE])
    for image in images.values():
        print(image)
