# Reproduce the scientific figures · 科研图件复现

Run from a repository checkout, with Python 3.11 or later in a virtual environment. The installable Skill is in [skills/scientific-plotting](../skills/scientific-plotting/). Tests and the gallery generators live outside it. Neither OriginPro nor a TeX installation is needed for the included examples.

## Rebuild

On Windows, use `py -3.11 -m venv .venv` and `.\.venv\Scripts\Activate.ps1`. On Linux or macOS, use `python3 -m venv .venv` and `. .venv/bin/activate`. If activation is unavailable, use the interpreter path in the virtual environment for each command.

```sh
python -m pip install --require-hashes --only-binary=:all: -r requirements.lock.txt
python -m pip check
python -m unittest discover -s tests -v
python examples/rebuild_gallery.py --output output/gallery
python tests/verify_gallery.py output/gallery
python examples/domain_examples.py --output output/domains
```

The [lock file](../requirements.lock.txt) targets CPython 3.11. For another supported runtime, install `python -m pip install -r requirements.in -r tests/requirements.in` and record the resolved package versions. The lock is refreshed from [runtime requirements](../requirements.in) and [test requirements](../tests/requirements.in) with `uv pip compile requirements.in tests/requirements.in --python 3.11 --only-binary :all: --generate-hashes --output-file requirements.lock.txt`. Review dependency changes before updating it. The example data need no network access after dependency installation.

- [Six input tables and metadata](gallery/data/) drive the seven regular panels. All are **synthetic**. [make_synthetic_data.py](../examples/make_synthetic_data.py) can create a separate fixture copy using `python examples/make_synthetic_data.py output/new-inputs`. Use the supplied CSVs for byte comparisons. The legacy fixture uses a consecutive acquisition index within each sample and cycle. Explicit `acquisition_step` metadata overrides that synthetic convention. No sampling interval is assumed for ordinary user files.
- [rebuild_gallery.py](../examples/rebuild_gallery.py) reads the repository's synthetic tables and rebuilds Origin, Minimal and Nature with [generate_figures.py](../examples/generate_figures.py). Each style directory includes 21 rendered files, an analysis report, captions, inputs by reference and hash, the derived Nyquist and Raman columns, scripts and styles. The presentation banner uses 200 DPI, the 21 regular PNGs use 600 DPI. Its Chinese example falls back to English if no supported Chinese font is installed. For a single style use `python examples/generate_figures.py --preset nature --output output/nature`.
- [verify_gallery.py](../tests/verify_gallery.py) checks all 63 file hashes, physical dimensions, text, source identity and EIS ordinates. It replays the Origin delivery under `replayed/` and requires identical files in that same environment. Use a fresh output directory for the next build. Keep source files in the relative locations recorded in the report. For a moved bundle, pass its original synthetic input directory explicitly via `--data`. Only run trusted scripts from your own build.
- [domain_examples.py](../examples/domain_examples.py) produces six further panels, a combined overview and input/derived CSVs with figure metadata and captions. Use `--overview-only` for a fast render. A synthetic capacity interruption is retained, the LSV reference is declared, and the displayed DRT is already supplied. The synthetic XPS spectrum carries no peak assignments. PCA uses a centered, sample-standardized matrix and SVD. Pareto dominance requires feasibility, a non-worse value on both objectives and one strict improvement.
- Different operating systems, font sets, rendering backends and package versions can change bytes. Compare plotted values, direction, labels, visible dimensions and layout across platforms. Verify the final PDF in a viewer. The 211 mm high six-case overview is a documentation sheet. Use individual panels sized for the target journal for submission.

## Inspect real inputs

```sh
python skills/scientific-plotting/scripts/inspect_data.py evals/data/synthetic_measurements.csv --text-column batch
python skills/scientific-plotting/scripts/inspect_data.py docs/gallery/data/synthetic_cv.csv --chunk-size 100
python tests/benchmark_reader.py --rows 100000
```

- **数据保真**　为编号显式指定文本列，保留实验记录次序和前导零。Excel 区分公式、缓存缺失、错误和真实空白。先核对仪器格式及完整记录，再选择拟合、统计与单位换算。大整数统计保留精确边界，分号文件可用 `--delimiter ";" --decimal ,`。重复 JSON 键会被拒绝。
- **大表**　分块扫描逐行读取，不对全局重复数、分位数或离群候选做抽样猜测。独立 HDF5 和 NPY 数据可通过 `--row-start`、`--row-count` 选取行，HDF5 须指定 `--dataset`。部分读取的摘要只描述所选范围。批处理返回非零时，检查 JSON 的 `stage`、`error` 和其他成功条目。
- **可视化**　按用户明确要求、项目约定和预设逐项确定样式。项目 JSON 与样式示范见[偏好说明](../skills/scientific-plotting/references/journal-guidelines.md)。缺中文字体时配置本机可用字体。用 `--report` 保存诊断，用 `--strict` 在明显问题出现时停止发布。已确认的局部放大应明确说明裁切范围。多个系列颜色相近时优先检查点型、线型、直接标注或分面。
- **交付**　每次使用独立目录。普通导出在捕获目标写入异常时回滚已替换的文件，仍须避免同名并发写入。图中绘制的顶点可能包含分段共用的转折点或误差棒端点，不能据此计算独立样本数。原始数据、有效点数、处理约定和实验单位以核对过的输入为准。

## Evaluate the agent

Use the [blind exercise](../evals/README.md) in a fresh agent session. The [Python checks](../tests/) test readers, plotting helpers, example logic and transaction failure behavior. The [CI workflow](../.github/workflows/tests.yml) runs Python tests across Windows, Linux and macOS. Installing files for a harness, discovering them in that harness, and verifying an actual scientific task are separate checks.
