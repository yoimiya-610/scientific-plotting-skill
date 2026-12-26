"""Six additional, explicitly synthetic case studies. No experimental interpretations are implied."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

import generate_figures as gallery  # Locates the portable helpers and selects a headless backend.
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, MultipleLocator
from export_figure import export_figure
from inspect_data import read_tables, sha256_file
from plot_utils import figure_size, group_styles, panel_letters, publication_style, resolved_fonts
from validate_figure import audit_figure, validate_exports


FEATURES = ["conductivity_ms_cm", "viscosity_mpa_s", "stability_v", "capacity_mah_g"]
DOMAINS = ("battery", "lsv", "drt", "xps", "pca", "pareto")


def synthetic_tables():
    """Each table is generated independently of any user data or reference spectra."""
    rng = np.random.default_rng(68431)
    cycle = np.arange(1, 61)
    q_in = 169 - 0.43 * cycle + rng.normal(0, 0.8, len(cycle))
    q_out = q_in * (0.994 - 0.039 * np.exp(-(cycle - 1) / 4) + rng.normal(0, 0.0014, len(cycle)))
    # Both components are deliberately absent for a recorded interruption.
    q_in[22] = q_out[22] = np.nan
    voltage = np.linspace(-0.1, 1.2, 170)
    t = np.geomspace(1e-5, 1e2, 160)
    energy = np.linspace(279, 295, 260)
    x, y = rng.normal(size=(2, 36))
    variation = rng.normal(0, 0.15, len(x))
    return {
        "battery": pd.DataFrame({"cycle": cycle, "charge_mah_g": q_in, "discharge_mah_g": q_out}),
        "lsv": pd.DataFrame({"potential_v": voltage, "current_ma": 0.04 + 0.1 * voltage
                             + 0.66 * np.exp(-((voltage - .37) / .078) ** 2) + .035 * np.exp((voltage - .68) * 8.1)}),
        "drt": pd.DataFrame({"tau_s": t, "gamma_per_ln_tau_ohm":
                             18 * np.exp(-((np.log10(t) + 2.7) / .45) ** 2)
                             + 10 * np.exp(-((np.log10(t) - .15) / .67) ** 2)}),
        "xps": pd.DataFrame({"binding_energy_ev": energy, "intensity_cps":
                             115 + 9 * (energy - 279) + 710 * np.exp(-((energy - 284.6) / .98) ** 2)
                             + 390 * np.exp(-((energy - 287.9) / 1.39) ** 2) + rng.normal(0, 10, len(energy))}),
        "pca": pd.DataFrame({"sample": [f"M{i:02d}" for i in range(1, 37)],
                             "series": np.where(x >= 0, "Series A", "Series B"),
                             FEATURES[0]: 6 + x + variation, FEATURES[1]: 9 - 1.8*x + .6*y,
                             FEATURES[2]: 4 + .15*y + .04*x, FEATURES[3]: 162 + 5*x + 7*y - 4*variation}),
        "pareto": pd.DataFrame({"candidate": list("ABCDEFGHIJKL"), "cost_index": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
                                "capacity_mah_g": [114, 134, 128, 151, 137, 144, 163, 149, 173, 161, 185, 159],
                                "feasible": [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1]}),
    }


def coulombic_efficiency(frame):
    """Same-cycle discharge/charge on the supplied specific-capacity basis."""
    numerator, denominator = frame["discharge_mah_g"], frame["charge_mah_g"]
    valid = (denominator > 0) & np.isfinite(denominator) & (numerator >= 0) & np.isfinite(numerator)
    return 100 * numerator.where(valid) / denominator.where(valid)


def principal_components(frame):
    matrix = frame[FEATURES].to_numpy(dtype=float)
    if len(matrix) < 2 or not np.isfinite(matrix).all():
        raise ValueError("PCA requires complete finite observations. No imputation is performed.")
    center, scale = matrix.mean(axis=0), matrix.std(axis=0, ddof=1)
    if not (scale > 0).all():
        raise ValueError("A constant feature has no sample standard deviation")
    z = (matrix - center) / scale
    _, singular, vt = np.linalg.svd(z, full_matrices=False)
    # Orient each vector using its largest absolute coefficient for reproducible signs.
    signs = np.sign(vt[np.arange(len(vt)), np.abs(vt).argmax(axis=1)])
    loadings = vt.T * signs
    fractions = singular**2 / (singular**2).sum()
    return z @ loadings, loadings, fractions, center, scale


def pareto_mask(cost, capacity, feasible):
    """Minimize cost and maximize capacity. Equal feasible pairs do not dominate one another."""
    cost, capacity, feasible = map(np.asarray, (cost, capacity, feasible))
    if cost.ndim != 1 or not (cost.shape == capacity.shape == feasible.shape):
        raise ValueError("Supply aligned vectors")
    if not np.isin(feasible, [0, 1]).all() or not (np.isfinite(cost).all() and np.isfinite(capacity).all()):
        raise ValueError("Declare all feasibility flags and finite objectives")
    keep = np.zeros(len(cost), dtype=bool)
    order = np.flatnonzero(feasible)
    order = order[np.lexsort((-capacity[order].astype(float), cost[order]))]
    best, best_cost = -np.inf, None
    for idx in order:
        if capacity[idx] > best:
            best, best_cost = capacity[idx], cost[idx]
        keep[idx] = capacity[idx] == best and cost[idx] == best_cost
    return keep


def derive(tables):
    scores, loadings, fractions, center, scale = principal_components(tables["pca"])
    candidates = tables["pareto"]
    front = pareto_mask(candidates.cost_index, candidates.capacity_mah_g, candidates.feasible)
    return {
        "battery": tables["battery"].assign(efficiency_pct=coulombic_efficiency(tables["battery"])),
        "pca": tables["pca"][["sample", "series"]].assign(PC1=scores[:, 0], PC2=scores[:, 1]),
        "pca_loadings": pd.DataFrame({"feature": FEATURES, "center": center, "sample_sd": scale,
                                      "PC1": loadings[:, 0], "PC2": loadings[:, 1]}),
        "pareto": candidates.assign(nondominated=front),
    }, fractions


def _axis_limits(ax):
    ax.xaxis.set_major_locator(MaxNLocator(5, steps=[1, 2, 5, 10]))
    ax.yaxis.set_major_locator(MaxNLocator(5, steps=[1, 2, 5, 10]))


def draw_domain(name, fig, cell, tables, derived, fractions):
    """Cell is a GridSpec slot. Keep efficiency on its own aligned scale."""
    colors = [style["color"] for style in group_styles(["A", "B", "C"]).values()]
    data = tables[name]
    if name == "battery":
        grid = cell if isinstance(cell, tuple) else cell.subgridspec(2, 1, height_ratios=[1.25, 1], hspace=0.04)
        top = fig.add_subplot(grid[0])
        bottom = fig.add_subplot(grid[1], sharex=top)
        top.plot(data.cycle, data.discharge_mah_g, color=colors[0], linewidth=1.05)
        top.set_ylabel("Capacity\n(mAh g⁻¹)")
        top.tick_params(labelbottom=False)
        bottom.plot(data.cycle, derived["battery"].efficiency_pct, color=colors[1], linewidth=1.05)
        bottom.set(xlabel="Cycle", ylabel="CE (%)")
        bottom.xaxis.set_major_locator(MaxNLocator(5, integer=True))
        top.yaxis.set_major_locator(MultipleLocator(5))
        bottom.yaxis.set_major_locator(MaxNLocator(3))
        return top
    ax = fig.add_subplot(cell)
    _axis_limits(ax)
    if name == "lsv":
        ax.plot(data.potential_v, data.current_ma, color=colors[0])
        ax.set(xlabel="Potential (V vs Ag/AgCl)", ylabel="Current (mA)")
    elif name == "drt":
        if not (data.tau_s > 0).all():
            raise ValueError("A logarithmic relaxation-time axis requires positive τ")
        ax.semilogx(data.tau_s, data.gamma_per_ln_tau_ohm, color=colors[2])
        ax.set(xlabel="Relaxation time, τ (s)", ylabel="γ(ln τ) (Ω)")
    elif name == "xps":
        ax.plot(data.binding_energy_ev, data.intensity_cps, color=colors[0], linewidth=1.05)
        ax.invert_xaxis()
        ax.set(xlabel="Binding energy (eV)", ylabel="Intensity (counts s⁻¹)")
    elif name == "pca":
        ax.axhline(0, color="0.78", lw=0.6, zorder=0)
        ax.axvline(0, color="0.78", lw=0.6, zorder=0)
        for label, spec in group_styles(derived["pca"].series.unique()).items():
            p = derived["pca"].loc[derived["pca"].series == label]
            ax.scatter(p.PC1, p.PC2, marker=spec["marker"], c=spec["color"], s=19, label=label)
        ax.set(xlabel=f"PC1 ({fractions[0]:.1%})", ylabel=f"PC2 ({fractions[1]:.1%})")
        ax.legend(loc="lower right", bbox_to_anchor=(1, 1.02), ncols=2, columnspacing=0.85, handletextpad=.25)
    elif name == "pareto":
        front = derived[name].nondominated
        feasible = data.feasible == 1
        for mask, label, color, marker in ((feasible & ~front, "Other", "0.54", "o"),
                                           (front, "Pareto", colors[0], "D"), (~feasible, "Excluded", colors[1], "x")):
            ax.scatter(data.cost_index[mask], data.capacity_mah_g[mask], marker=marker, color=color, s=22, label=label)
        ax.set(xlabel="Cost index (minimize)", ylabel="Capacity (mAh g⁻¹)")
        ax.xaxis.set_major_locator(MultipleLocator(2))
        ax.legend(loc="lower right", bbox_to_anchor=(1, 1.02), ncols=3, columnspacing=0.75,
                  handletextpad=0.35, handlelength=0.95)
    else:
        raise ValueError(name)
    return ax


def build(names, tables, derived, fractions):
    combo = len(names) > 1
    size = figure_size("double" if combo else "single", height_mm=211 if combo else 78)
    fig = plt.figure(figsize=size, layout="constrained")
    if combo:
        if tuple(names) != DOMAINS:
            raise ValueError("Use the full six-panel overview or one domain at a time.")
        grid = fig.add_gridspec(6, 2)
        cells = [(grid[0, 0], grid[1, 0]), grid[0:2, 1], grid[2:4, 0], grid[2:4, 1], grid[4:6, 0], grid[4:6, 1]]
    else:
        cells = [fig.add_gridspec(1, 1)[0]]
    axes = [draw_domain(name, fig, cell, tables, derived, fractions) for name, cell in zip(names, cells, strict=True)]
    if combo:
        panel_letters(axes)
    return fig


def run(output, preset="origin", overview_only=False):
    output = Path(output).resolve()
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("Use a new output folder so previous runs stay reproducible")
    raw, data, figures = (output / name for name in ("input", "data", "figures"))
    for folder in (raw, data, figures):
        folder.mkdir(exist_ok=True, parents=True)
    tables = {}
    sources = {}
    for name, source in synthetic_tables().items():
        path = raw / f"synthetic_{name}.csv"
        source.to_csv(path, index=False, lineterminator="\n")
        sources[path] = sha256_file(path)
        tables[name] = read_tables(path, header="present")[0]["table"]
    derived, fractions = derive(tables)
    for name, table in derived.items():
        table.to_csv(data / f"synthetic_{name}.csv", index=False, lineterminator="\n")
    meta = dict(data_status="synthetic", seed=68431, preset=preset, dpi=600,
                source_sha256={p.name: digest for p, digest in sources.items()},
                pca_explained_variance=fractions.tolist(), panels=list(DOMAINS), figures={})
    entries = [("domains", DOMAINS)]
    if not overview_only:
        entries.extend((name, [name]) for name in DOMAINS)
    with publication_style(preset):
        meta["fonts"] = resolved_fonts()
        for name, names in entries:
            fig = build(names, tables, derived, fractions)
            try:
                audit = audit_figure(fig)
                if audit["warnings"]:
                    raise RuntimeError(f"{name}: {audit['warnings']}")
                files = export_figure(fig, figures / f"synthetic_{name}", protected_sources=sources, strict=True)
                width, height = fig.get_size_inches() * 25.4
                checks = validate_exports(files.values(), dpi=600, width_mm=width, height_mm=height, require_text=True)
                for item in checks:
                    if item["errors"]:
                        raise RuntimeError(item)
                    item["file"] = Path(item["file"]).name
                meta["figures"][name] = {"audit": audit, "exports": checks}
            finally:
                plt.close(fig)
    if not all(sha256_file(path) == old for path, old in sources.items()):
        raise RuntimeError("A synthetic source changed while rendering")
    (output / "plot_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2,
                                                         allow_nan=False) + "\n", encoding="utf-8")
    (output / "figure_captions.md").write_text(f"""# Synthetic examples

All panels are simulated with seed 68431. No experimental observations are implied.

- **a · Battery.** Specific discharge capacity and same-cycle Coulombic efficiency (CE). CE is 100 times discharge divided by positive charge capacity. Cycle 23 is missing and stays open on both axes.
- **b · LSV.** Synthetic potential vs Ag/AgCl, in acquisition order. No onset or decomposition assignment.
- **c · DRT.** Supplied synthetic γ per unit natural logarithm of relaxation time, on a logarithmic time axis. No inversion or peak assignments.
- **d · XPS.** Synthetic intensity vs binding energy shown from high to low. No smoothing, subtraction or chemical assignment.
- **e · PCA.** Four features centered and scaled by sample standard deviation (ddof 1). SVD of 36 complete rows. PC1 and PC2 explain {fractions[0]:.2%} and {fractions[1]:.2%}. Series labels are synthetic and excluded from the PCA. Scores and component vectors are in data/.
- **f · Pareto.** Among feasible candidates, minimize cost and maximize specific capacity. Dominance requires at least one strict improvement with no deterioration. The excluded candidate is visible and does not participate. No interpolation.
""", encoding="utf-8")
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=gallery.ROOT / "output" / "domains")
    parser.add_argument("--preset", choices=gallery.WIDTHS, default="origin")
    parser.add_argument("--overview-only", action="store_true")
    args = parser.parse_args()
    results = run(args.output, args.preset, args.overview_only)
    print(f"Exported {len(results['figures'])} synthetic figure sets in {args.output}")
