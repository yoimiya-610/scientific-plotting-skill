"""Render seven synthetic figures whose encodings were selected from their measurement semantics."""

import argparse
import json
import os
import platform
import shutil
import sys
import warnings
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORKSPACE_SKILL = (ROOT / "skills" if (ROOT / "skills/scientific-plotting").is_dir() else ROOT) / "scientific-plotting" / "scripts"
DEFAULT_DATA = ROOT / "docs/gallery/data" if (ROOT / "docs/gallery/data").is_dir() else HERE / "synthetic"
HELPERS = HERE if (HERE / "plot_utils.py").is_file() else WORKSPACE_SKILL
sys.path.insert(0, str(HELPERS))
if HELPERS == WORKSPACE_SKILL:
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".mplconfig"))

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import mpltern  # noqa: F401, registers the ternary projection
import numpy as np
from matplotlib.ticker import AutoMinorLocator, MaxNLocator

from export_figure import export_figure
from inspect_data import profile_table, read_tables, sha256_file
from plot_utils import ASSETS, WIDTHS, figure_size, group_styles, panel_letters, publication_style
from validate_figure import audit_figure, validate_exports


HEIGHTS_MM = {
    "cv": 65, "nyquist": 57, "groups": 64, "screening": 69,
    "ternary": 76, "raman": 66, "multipanel": 124,
}
DECISIONS = {
    "cv": ("按采集顺序连线的 CV", "电位往返是同一扫描路径，散点会模糊回转关系，按电位重排会改写轨迹。"),
    "nyquist": ("等比例 Nyquist 散点", "测量覆盖离散频点，实虚部轨迹及感抗区域比连线或单频趋势更适合回答阻抗形状问题。"),
    "groups": ("分组散点与中位数", "分组展示各条观测，直接显示所有点可判断差异及离散程度，优于只显示均值或箱体。"),
    "screening": ("按实际参数网格的热图", "两独立参数组成规则网格，需同时定位响应与未测单元，无依据的等高线插值会改变网格信息。"),
    "ternary": ("带响应色标的三元散点", "三个摩尔分数受闭合约束，三元坐标同时呈现组成且显示每个实际取样位置。"),
    "raman": ("纵向偏移的 Raman 堆叠线图", "比较重叠谱线中的峰位置与形状，固定纵向偏移便于区分条件。"),
    "multipanel": ("四面板组合", "把对应合成示例的 CV、阻抗、组间响应与筛选结果放在同一视觉系统中，保留各自单位和刻度。"),
}


def read_inputs(folder):
    with (folder / "synthetic_metadata.json").open(encoding="utf-8") as handle:
        metadata = json.load(handle)
    if metadata["data_status"] != "synthetic":
        raise ValueError("This example expects the explicitly synthetic dataset")
    names = ("cv", "eis", "groups", "screening", "ternary", "raman")
    tables = {name: read_tables(folder / f"synthetic_{name}.csv", header="present")[0]["table"] for name in names}
    if (metadata["ternary"].get("component_basis") != "mole fraction"
            or metadata["ternary"].get("component_sum") != 1):
        raise ValueError("Gallery axes require documented mole fractions that sum to one")
    for label, key, unit in (("groups", "response_unit", "mA"), ("screening", "response_unit", "mA"),
                             ("raman", "shift_unit", "cm⁻¹"), ("raman", "intensity_unit", "a.u.")):
        if metadata[label].get(key) != unit:
            raise ValueError(f"Check {label}.{key} before using these synthetic figure labels")
    return tables, metadata


def nyquist_ordinate(frame, column, convention):
    values = frame[column]
    if convention == "Im(Z)":
        return -values
    if convention in {"−Im(Z)", "-Im(Z)"}:
        return values
    raise ValueError("EIS imaginary-column definition is required before plotting −Z″")


def validated_composition(frame, expected_sum):
    columns = ["component_a", "component_b", "component_c"]
    values = frame[columns].to_numpy(dtype=float)
    if (not np.isfinite(values).all() or (values < 0).any()
            or not np.allclose(values.sum(axis=1), expected_sum, atol=1e-9, rtol=0)):
        raise ValueError("Composition must be finite, nonnegative and closed on the documented basis")
    return values.T


def _groups(frame, column="sample"):
    return frame.groupby(column, sort=False, dropna=False)


def prepare_eis(frame, metadata):
    """One ordinate for plots, row-by-row validation and the derived table."""
    column = metadata.get("imaginary_column")
    if column not in frame or metadata.get("impedance_unit") != "Ω":
        raise ValueError("Synthetic EIS requires a named imaginary column and impedance in Ω")
    if {"source_row", "plotted_minus_z_imag_ohm"}.intersection(frame):
        raise ValueError("Reserved derived column name in the supplied EIS data")
    values = nyquist_ordinate(frame, column, metadata.get("imaginary_definition"))
    return frame.assign(source_row=np.arange(1, len(frame) + 1), plotted_minus_z_imag_ohm=values)


def cv_segments(trace, metadata):
    """Split only at documented index discontinuities. Explicit NaNs also break the path."""
    sequence = trace["acquisition_index"]
    if sequence.isna().any() or not sequence.is_monotonic_increasing or not sequence.is_unique:
        raise ValueError("Unexpected CV acquisition order. Keep samples and cycles separate.")
    step = metadata.get("acquisition_step")
    x = trace["potential_v"].to_numpy(dtype=float, na_value=np.nan)
    y = trace["current_ma"].to_numpy(dtype=float, na_value=np.nan)
    gaps = []
    if step is not None:
        if not np.isfinite(step) or step <= 0:
            raise ValueError("CV acquisition_step must be a documented positive interval")
        indices = sequence.tolist()
        gaps = [i for i in range(1, len(indices)) if indices[i] - indices[i - 1] != step]
    elif len(sequence) >= 3 and sequence.diff().dropna().nunique() > 1:
        warnings.warn("Nonuniform CV indices. Check the instrument protocol before inferring gaps.",
                      UserWarning, stacklevel=2)
    if gaps:
        x, y = np.insert(x, gaps, np.nan), np.insert(y, gaps, np.nan)
    return x, y, gaps


def _cv_protocol(metadata):
    # The original seeded gallery did not store the unit-stride field. Its generator uses arange.
    cv = dict(metadata["cv"])
    if ("acquisition_step" not in cv and metadata.get("random_seed") == 42071
            and metadata.get("data_status") == "synthetic"
            and cv.get("acquisition_order") == "row order within sample and cycle"):
        cv.update(acquisition_step=1, step_source="synthetic fixture v1, make_synthetic_data.py: arange")
    return cv


def plot_cv(ax, frame, metadata, styles):
    if metadata.get("current_unit", "mA") != "mA":
        raise ValueError("Synthetic current_ma requires mA. Confirm units before conversion.")
    seen = set()
    for (sample, _cycle), trace in _groups(frame, ["sample", "cycle"]):
        x, y, _ = cv_segments(trace, metadata)
        appearance = styles[sample]
        ax.plot(x, y, label=sample if sample not in seen else "_nolegend_",
                color=appearance["color"], linestyle=appearance["linestyle"])
        seen.add(sample)
    reference = metadata.get("potential_reference")
    ax.set(xlabel=f"Potential (V vs {reference})" if reference else "Potential (V, reference unknown)",
           ylabel="Current (mA)")
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.015), borderaxespad=0, ncols=2)
    ax.xaxis.set_major_locator(MaxNLocator(6, steps=[1, 2, 5, 10]))
    ax.yaxis.set_major_locator(MaxNLocator(6, steps=[1, 2, 5, 10]))
    ax.xaxis.set_minor_locator(AutoMinorLocator(2))
    ax.yaxis.set_minor_locator(AutoMinorLocator(2))


def plot_nyquist(ax, frame, metadata, styles, *, prepared=None):
    view = prepare_eis(frame, metadata) if prepared is None else prepared
    for sample, trace in _groups(view):
        props = styles[sample]
        values = trace["plotted_minus_z_imag_ohm"]
        ax.plot(trace["z_real_ohm"], values, marker=props["marker"], linestyle="none",
                markersize=0.87 * mpl.rcParams["lines.markersize"], markerfacecolor=ax.get_facecolor(),
                color=props["color"], label=sample)
    ax.axhline(0, color="0.75", linewidth=0.6, zorder=0)
    ax.set(xlabel="Z′ (Ω)", ylabel="−Z″ (Ω)", aspect="equal")
    ax.set_adjustable("box")
    ax.set_anchor("N")
    ax.xaxis.set_major_locator(MaxNLocator(6, steps=[1, 2, 5, 10]))
    ax.yaxis.set_major_locator(MaxNLocator(5, steps=[1, 2, 5, 10]))
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.015), borderaxespad=0,
              handlelength=0.8, ncols=2, columnspacing=0.9)


def plot_groups(ax, frame, styles):
    labels = []
    for index, (sample, group) in enumerate(_groups(frame)):
        props = styles[sample]
        responses = group["response_ma"]
        offsets = np.linspace(-0.2, 0.2, len(group)) if len(group) > 1 else np.zeros(1)
        ax.plot(index + offsets, responses, marker=props["marker"], linestyle="none", color=props["color"],
                markeredgecolor=ax.get_facecolor(), markeredgewidth=0.4, zorder=3)
        ax.hlines(responses.median(), index - 0.29, index + 0.29, color=mpl.rcParams["text.color"],
                  linewidth=1.1, zorder=2)
        labels.append(f"{sample}\n(n = {responses.count()})")
    ax.set_xticks(np.arange(len(labels)), labels)
    ax.tick_params(axis="x", length=0)
    ax.margins(x=0.17)
    ax.set(ylabel="Response (mA)", xlabel="Sample")
    ax.yaxis.set_major_locator(MaxNLocator(5))


def screening_grid(frame):
    return frame.pivot(index="concentration_mol_l", columns="temperature_c", values="response_ma")


def add_colorbar(fig, ax, plotted, *, shrink=1):
    bar = fig.colorbar(plotted, ax=ax, fraction=0.075, pad=0.055, shrink=shrink)
    bar.set_label("Response (mA)")
    bar.locator = MaxNLocator(5)
    bar.update_ticks()
    return bar


def plot_screening(ax, frame):
    grid = screening_grid(frame)
    ax.grid(False)
    ax.tick_params(length=0)
    cmap = mpl.colormaps[mpl.rcParams["image.cmap"]].with_extremes(bad="#ECEEF1")
    points = ax.pcolormesh(grid.columns, grid.index, grid.to_numpy(), cmap=cmap, shading="nearest")
    for row, column in zip(*np.nonzero(grid.isna().to_numpy())):
        ax.text(grid.columns[column], grid.index[row], "×", ha="center", va="center", color="0.22")
    ax.set(xlabel="Temperature (°C)", ylabel=r"Concentration (mol L$^{-1}$)")
    ax.set_xticks(grid.columns)
    ax.set_yticks(grid.index)
    add_colorbar(ax.figure, ax, points)


def plot_ternary(ax, frame, metadata):
    a, b, c = validated_composition(frame, metadata["component_sum"])
    values = ax.scatter(a, b, c, c=frame["response_ma"], cmap=mpl.rcParams["image.cmap"], s=26,
                        edgecolor="0.23", linewidth=0.35, zorder=3, clip_on=False)
    ax.set_tlabel("A (mole fraction)", labelpad=3)
    ax.set_llabel("B", labelpad=8)
    ax.set_rlabel("C", labelpad=8)
    for axis in (ax.taxis, ax.laxis, ax.raxis):
        axis.set_ticks([0.25, 0.5, 0.75])
    ax.grid(color="0.86", linewidth=0.55)
    add_colorbar(ax.figure, ax, values, shrink=0.72)


def plot_raman(ax, frame, styles, offsets):
    for sample, spectrum in _groups(frame):
        props = styles[sample]
        x = spectrum["shift_cm_inverse"]
        y = spectrum["intensity_au"] + offsets[sample]
        ax.plot(x, y, color=props["color"], linestyle=props["linestyle"], label=sample)
        ax.annotate(sample, (x.iloc[-1], y.iloc[-1]), xytext=(5, 0), textcoords="offset points",
                    ha="left", va="center", color=props["color"], fontsize=mpl.rcParams["legend.fontsize"])
    ax.set(xlabel=r"Raman shift (cm$^{-1}$)", ylabel="Intensity (a.u., offset)")
    ax.set_yticks([])
    lo, hi = frame["shift_cm_inverse"].agg(["min", "max"])
    ticks = MaxNLocator(5).tick_values(lo, hi)
    ax.set_xticks(ticks[(ticks >= lo) & (ticks <= hi)])
    ax.set_xlim(lo - 0.04 * (hi - lo), hi + 0.32 * (hi - lo))
    ax.margins(y=0.105)


def build_figures(tables, metadata, *, preset, prepared=None):
    if prepared is None:
        prepared = prepare_eis(tables["eis"], metadata["eis"])
    group_names = list(dict.fromkeys(sample for table in tables.values() if "sample" in table for sample in table["sample"]))
    styles = group_styles(group_names)
    offsets = {sample: index * 1.1 for index, sample in enumerate(tables["raman"]["sample"].unique())}

    def size(name):
        return figure_size("single" if name != "multipanel" else "double", height_mm=HEIGHTS_MM[name], preset=preset)

    plots = {
        "cv": lambda ax: plot_cv(ax, tables["cv"], _cv_protocol(metadata), styles),
        "nyquist": lambda ax: plot_nyquist(ax, tables["eis"], metadata["eis"], styles, prepared=prepared),
        "groups": lambda ax: plot_groups(ax, tables["groups"], styles),
        "screening": lambda ax: plot_screening(ax, tables["screening"]),
        "ternary": lambda ax: plot_ternary(ax, tables["ternary"], metadata["ternary"]),
        "raman": lambda ax: plot_raman(ax, tables["raman"], styles, offsets),
    }
    for name, plot in plots.items():
        subplot_kw = {"projection": "ternary"} if name == "ternary" else None
        fig, ax = plt.subplots(figsize=size(name), layout="constrained", subplot_kw=subplot_kw)
        plot(ax)
        yield name, fig, offsets

    fig, axes = plt.subplots(2, 2, figsize=size("multipanel"), layout="constrained")
    fig.get_layout_engine().set(h_pad=0.055, w_pad=0.07, hspace=0.05, wspace=0.07)
    for ax, name in zip(axes.flat, ("cv", "nyquist", "groups", "screening")):
        plots[name](ax)
    # Leave space around both dense high-frequency clusters without stretching the arcs.
    axes[0, 1].margins(x=0.07, y=0.24)
    panel_letters(axes.flat)
    yield "multipanel", fig, offsets


def measurement_summary(tables, metadata, view, offsets):
    cv = _cv_protocol(metadata)
    traces = []
    for (sample, cycle), trace in _groups(tables["cv"], ["sample", "cycle"]):
        x, y, breaks = cv_segments(trace, cv)
        traces.append(dict(sample=str(sample), cycle=str(cycle), rows=len(trace),
                           plotted=int((np.isfinite(x) & np.isfinite(y)).sum()),
                           break_before=[int(trace["acquisition_index"].iloc[i]) for i in breaks]))
    spectra = []
    for sample, trace in _groups(view):
        valid = (np.isfinite(trace["z_real_ohm"]) & np.isfinite(trace["plotted_minus_z_imag_ohm"]))
        spectra.append(dict(sample=str(sample), plotted=int(valid.sum()),
                            frequencies=int(trace.loc[valid, "frequency_hz"].nunique())))
    groups = {str(name): int(group["response_ma"].count()) for name, group in _groups(tables["groups"])}
    grid = screening_grid(tables["screening"])
    missing = [[float(grid.columns[j]), float(grid.index[i])] for i, j in zip(*np.where(grid.isna()))]
    return dict(cv=traces, cv_protocol=cv, eis=spectra, eis_column=metadata["eis"]["imaginary_column"],
                eis_definition=metadata["eis"]["imaginary_definition"], groups=groups,
                replication=metadata["groups"].get("replication", "replication unknown"),
                missing_settings=missing, compositions=len(tables["ternary"]),
                offsets={str(k): v for k, v in offsets.items()})


def describe(summary):
    protocol = summary["cv_protocol"]
    rate = protocol.get("scan_rate_mv_s")
    return dict(
        reference=protocol.get("potential_reference") or "reference unknown",
        rate=f"{rate:g} mV s⁻¹" if rate is not None else "scan rate unknown",
        cv=", ".join(f"{r['sample']} (cycle {r['cycle']}) {r['plotted']}/{r['rows']}" for r in summary["cv"]),
        gaps=sum(len(item["break_before"]) for item in summary["cv"]),
        eis=", ".join(f"{r['sample']} {r['plotted']} points, {r['frequencies']} frequencies" for r in summary["eis"]),
        operation="negated once" if summary["eis_definition"] == "Im(Z)" else "used as supplied",
        groups=", ".join(f"{n} n = {count}" for n, count in summary["groups"].items()),
        settings=", ".join(f"{t:g} °C at {c:g} mol L⁻¹" for t, c in summary["missing_settings"]) or "none",
        offsets=", ".join(f"{k} {v:g}" for k, v in summary["offsets"].items()),
    )


def captions(summary):
    d = describe(summary)
    return f"""# Synthetic figure captions

- **CV.** Synthetic scans in acquisition order. Reference {d['reference']}, {d['rate']}. Plotted points / records by cycle — {d['cv']}. Documented acquisition breaks — {d['gaps']}. Missing values are left as gaps.
- **Nyquist.** Synthetic impedance in Ω at equal axis scale. {d['eis']}. The ordinate is −Im(Z). The field {summary['eis_column']} ({summary['eis_definition']}) was {d['operation']}.
- **Groups.** Synthetic response ({summary['replication']}). {d['groups']}. Horizontal offsets separate observations. Horizontal bars indicate medians.
- **Screening.** Synthetic response at measured grid centers. Missing combinations (×) — {d['settings']}.
- **Ternary.** Synthetic response for {summary['compositions']} supplied compositions. The three mole fractions sum to one.
- **Raman.** Synthetic spectra with vertical display offsets in a.u. — {d['offsets']}. No baseline correction or normalization was applied.
- **Multipanel.** Synthetic data showing (a) cyclic voltammetry, (b) Nyquist impedance, (c) group response and (d) parameter screening. Definitions and counts follow the corresponding panels above.
"""


def verify_eis(ax, view):
    """Check the actual artist arrays against the derived table, including sign and order."""
    groups = list(_groups(view))
    lines = [line for line in ax.lines if line.get_linestyle().lower() == "none"]
    if len(lines) != len(groups):
        raise ValueError("Nyquist trace count differs from the derived data")
    for line, (name, subset) in zip(lines, groups):
        if str(name) != line.get_label():
            raise ValueError("Nyquist sample labels differ from the derived data")
        np.testing.assert_array_equal(line.get_xdata(), subset["z_real_ohm"])
        np.testing.assert_array_equal(line.get_ydata(), subset["plotted_minus_z_imag_ohm"])


def relative_path(path, folder):
    try:
        return Path(os.path.relpath(path, folder)).as_posix()
    except ValueError:
        return Path(path).as_posix()


def write_reproduction(output, data, tables, metadata, profile, offsets, preferred_style, style_used, sources, prepared):
    for subdirectory in ("scripts", "styles", "data"):
        (output / subdirectory).mkdir(exist_ok=True)
    for source, dest in [(Path(__file__), output / "scripts" / "generate_figures.py"),
                         *((path, output / "scripts" / path.name) for path in HELPERS.glob("*.py")),
                         *((path, output / "styles" / path.name) for path in ASSETS.iterdir() if path.is_file()),
                         (HELPERS.parent / "LICENSE", output / "LICENSE"),
                         (ROOT / "requirements.lock.txt", output / "requirements.lock.txt")]:
        if source.resolve() != dest.resolve() and source.is_file():
            shutil.copyfile(source, dest)

    summary = measurement_summary(tables, metadata, prepared, offsets)
    derived_path = output / "data" / "synthetic_nyquist_ordinate.csv"
    prepared.to_csv(derived_path, index=False)
    reread = read_tables(derived_path, header="present")[0]["table"]
    for column in ("source_row", "frequency_hz", "z_real_ohm", "plotted_minus_z_imag_ohm"):
        np.testing.assert_array_equal(reread[column].to_numpy(), prepared[column].to_numpy())
    np.testing.assert_array_equal(reread["sample"].astype(str), prepared["sample"].astype(str))
    raman = tables["raman"]
    offset_column = raman["sample"].map(offsets)
    raman.assign(display_offset_au=offset_column, displayed_intensity_au=raman["intensity_au"] + offset_column).to_csv(
        output / "data" / "synthetic_raman_display_values.csv", index=False)

    versions = {}
    for name in ("numpy", "pandas", "matplotlib", "scienceplots", "mpltern", "pypdf", "Pillow"):
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            versions[name] = None
    record = {
        "data_status": "synthetic", "python": platform.python_version(),
        "versions": versions, "measurements": summary, "eis_artists_and_export_verified": True,
        "preset": preferred_style, "scienceplots_applied": style_used, "dpi": 600,
        "font": mpl.font_manager.FontProperties(family=mpl.rcParams["font.family"]).get_name(),
        "sources": [{"path": relative_path(path, output), "sha256": digest} for path, digest in sources.items()],
        "source_metadata": metadata,
        "tables": {name: profile_table(table) for name, table in tables.items()},
        "figures": profile,
    }
    (output / "plot_metadata.json").write_text(json.dumps(record, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    (output / "figure_captions.md").write_text(captions(summary), encoding="utf-8")
    command = f'python scripts/generate_figures.py --data "{relative_path(data, output)}" --output "../synthetic-rebuilt" --preset {preferred_style}'
    (output / "analysis_report.md").write_text(report(tables, profile, offsets, preferred_style, command, summary), encoding="utf-8")


def report(tables, profile, offsets, preset, command, summary):
    d = describe(summary)
    direction = "取负一次" if summary["eis_definition"] == "Im(Z)" else "纵坐标沿用原值"
    frequencies = "，".join(f"{row['sample']} 有 {row['plotted']} 个点、{row['frequencies']} 个频率"
                            for row in summary["eis"])
    grid = screening_grid(tables["screening"])
    peak = tables["screening"].loc[tables["screening"]["response_ma"].idxmax()]
    medians = ", ".join(f"{sample} {part['response_ma'].median():.2f} mA" for sample, part in _groups(tables["groups"]))
    rows = ["# 合成数据绘图分析", "", "全部输入均为 synthetic。输入和 SHA-256 记录在 `plot_metadata.json`。", "",
            "| 图件 | 图型 | 依据 |", "| --- | --- | --- |"]
    rows.extend(f"| `{name}` | {chart} | {rationale} |" for name, (chart, rationale) in DECISIONS.items())
    rows.extend(["", "## 客观结果与处理", "",
                 f"- CV 参比为 {d['reference']}，速率为 {d['rate']}。按采集顺序保留有效点/记录数 {d['cv']}，确认的断口 {d['gaps']} 处。",
                 f"- Nyquist 中{frequencies}。原始列 {summary['eis_column']} 表示 {summary['eis_definition']}，{direction}。图和派生表已逐点核对。",
                 f"- synthetic 观测数 {d['groups']}。样品中位数分别为 {medians}。等距水平错位仅用于显示，响应原值直接绘制。",
                 f"- 参数网格大小为 {grid.shape[0]} × {grid.shape[1]}，缺失 {int(grid.isna().sum().sum())} 个设置。最大网格观测值在 {peak['temperature_c']:g} °C、{peak['concentration_mol_l']:g} mol L⁻¹，响应 {peak['response_ma']:.2f} mA。该位置仅是在已取样设置中的最大值。",
                 f"- 三元摩尔分数闭合检查容差为 10⁻⁹，无补齐或重新归一化。Raman 显示偏移为 {', '.join(f'{name} {value:g}' for name, value in offsets.items())} a.u.，无基线校正。",
                 "- `data/` 保存 EIS 纵坐标与 Raman 显示偏移的派生表，CSV 原件保持不变。", "",
                 "## 文件与复现", "", f"`figures/` 包含 {len(profile)} 组 PNG（600 DPI）、PDF、SVG，样式预设为 `{preset}`。",
                 "每组文件都通过分辨率或物理尺寸验证，矢量文件通过文字检查。", "",
                 "在本交付目录中使用已安装依赖的 Python 运行以下命令，保留原数据的相对位置。", "", "```powershell", command, "```", ""])
    return "\n".join(rows)


def run(data, output, *, preset, overwrite):
    data, output = Path(data).resolve(), Path(output).resolve()
    if data.is_relative_to(output) or output.is_relative_to(data):
        raise ValueError("Use a task output folder separate from the raw fixtures")
    if output.exists() and any(output.iterdir()) and not overwrite:
        raise FileExistsError(f"Use a new output folder or --overwrite for known generated figures: {output}")
    sources = {path: sha256_file(path) for path in sorted(data.glob("synthetic_*")) if path.is_file()}
    tables, metadata = read_inputs(data)
    prepared = prepare_eis(tables["eis"], metadata["eis"])
    profile = {}
    with publication_style(preset) as style_used:
        for name, fig, offsets in build_figures(tables, metadata, preset=preset, prepared=prepared):
            if name in {"nyquist", "multipanel"}:
                verify_eis(fig.axes[int(name == "multipanel")], prepared)
            audit = audit_figure(fig)
            files = export_figure(fig, output / "figures" / f"synthetic_{name}",
                                  protected_sources=sources, overwrite=overwrite)
            width, height = fig.get_size_inches() * 25.4
            exports = validate_exports(files.values(), dpi=600, width_mm=width, height_mm=height, require_text=True)
            for item in exports:
                if item["errors"]:
                    raise RuntimeError(item)
                item["file"] = relative_path(item["file"], output)
            profile[name] = {"choice": DECISIONS[name][0], "reason": DECISIONS[name][1], "audit": audit, "exports": exports}
            plt.close(fig)
        if any(sha256_file(path) != previous for path, previous in sources.items()):
            raise RuntimeError("A source changed during figure generation")
        write_reproduction(output, data, tables, metadata, profile, offsets, preset, style_used, sources, prepared)
    return profile


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=DEFAULT_DATA, type=Path)
    parser.add_argument("--output", default=ROOT / "output" / "synthetic", type=Path)
    parser.add_argument("--preset", choices=WIDTHS, default="origin")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    results = run(args.data, args.output, preset=args.preset, overwrite=args.overwrite)
    print(f"Exported {len(results)} synthetic figures in three formats to {args.output}")
    for name, entry in results.items():
        for warning in entry["audit"]["warnings"]:
            print(f"{name}: {warning}")
