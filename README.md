# Scientific Plotting

Turn experimental, simulated, or model data into publication figures with a natural-language request. The agent chooses the chart, checks the data, and delivers a reproducible Python script. [Agent Skills specification](https://agentskills.io/specification)

上传数据，说明想比较什么，`scientific-plotting` 会检查数据、选择图型并生成可重跑的 Python 脚本。默认交付 **600 DPI PNG、PDF 和 SVG**，无需安装 OriginPro。

[三种风格 · Styles](#styles)  ·  [七类图件 · Gallery](#gallery)  ·  [扩展示例 · More](#more-scientific-examples)  ·  [安装 · Install](#install-with-the-skills-cli)  ·  [Python 环境](#set-up-python)  ·  [独立运行 · CLI](#run-without-an-agent)

## Scope / 适用范围

| 领域 / Area | 典型数据与图件 / Typical inputs and figures |
| --- | --- |
| 科研绘图 / Scientific plotting | 实验、模拟与模型数据 / Experimental, simulation, and model data. Group comparisons, error bars, and multipanel publication figures. |
| 电化学与电池 / Electrochemistry and batteries | CV、LSV、EIS、DRT，充放电曲线、循环寿命与库仑效率 / Charge–discharge curves, cycling, and coulombic efficiency. |
| 化学、材料与能源 / Chemistry, materials, and energy | Raman、FTIR、XPS、XRD，叠加谱图和样品对比 / Overlaid spectra and sample comparisons. |
| 高通量筛选 / High-throughput screening | 条件筛选、热图与三元组成图 / Parameter screening, heatmaps, and ternary plots. |

## Styles

**同一份循环伏安数据，三种画法** · Same synthetic CV data, three ways to present it · [CSV](docs/gallery/data/synthetic_cv.csv) · [元数据 / Metadata](docs/gallery/data/synthetic_metadata.json)

[![Synthetic CV comparison with Origin, Minimal with Chinese labels, and Nature in grayscale](docs/synthetic-cv-styles.png)](docs/synthetic-cv-styles.png)

| 风格 · Style | 直接对 Agent 说 · Example request |
| --- | --- |
| **Origin** · 默认 | 使用 scientific-plotting 的 Origin 风格叠加两组 CV，保留四边框和向内刻度。A 用蓝色实线，B 用橙色虚线。<br><br>Use scientific-plotting with Origin to overlay the CV scans. Keep the box frame and inward ticks. Draw A in solid blue and B in dashed orange. |
| **Minimal** · 简洁 | 使用 scientific-plotting 的 Minimal 风格画这两组 CV，去掉上、右边框，保留淡网格。改用中文标签、深蓝实线和酒红虚线。<br><br>Use scientific-plotting with Minimal for these CV scans. Use Chinese labels, a light grid, open axes, a solid navy line for A and a dashed burgundy line for B. |
| **Nature** · 紧凑 | 使用 scientific-plotting 的 Nature 风格排成单栏，改用衬线字体，分别用黑色实线和灰色虚线区分两组 CV，方便黑白打印。<br><br>Use scientific-plotting with Nature for a single-column CV figure. Use serif labels, a solid black line for A and a dashed gray line for B. |

中文标签、蓝红配色、灰阶和衬线字体都是上图的额外设置。下方图库使用三个预设的默认样式。Nature 是排版起点，投稿时请核对目标期刊的具体要求。

The banner includes custom colors, language and fonts. The gallery below shows the presets without those overrides. You can change one detail at a time, for example *“Keep this figure and change only Sample B to a purple dashed line.”*

## Gallery

**七类科研图 × 三种风格** · 21 figures rendered from **synthetic** data. Select a figure to open the full-resolution PNG.

1. [安装 Skill](#install-with-the-skills-cli) 并[配置 Python](#set-up-python)。点击各图标题旁的 CSV 链接，下载数据和[共用元数据](docs/gallery/data/synthetic_metadata.json)，或换成自己的数据并提供对应的单位、参比及符号约定。
2. 将文件交给 Agent，复制图下的中文或英文示例。想切换风格，只需在请求末尾加上“使用 Minimal 风格”或“使用 Nature 风格”。
3. 点击缩略图查看 600 DPI 原图。所有示例均为 **synthetic 合成数据**，仅演示绘图方法。

After setup, attach the linked CSV and [metadata](docs/gallery/data/synthetic_metadata.json), then use either prompt under the figure. Add *“Use Minimal”* or *“Use Nature”* to switch styles. When using your own data, supply its measurement conventions.

[CV](#1-cyclic-voltammetry) · [Nyquist](#2-nyquist-plot) · [分组比较](#3-group-comparison) · [筛选热图](#4-screening-heatmap) · [三元组成](#5-ternary-composition) · [Raman](#6-stacked-raman-spectra) · [组合图](#7-multipanel-figure)

### 1. Cyclic voltammetry

**循环伏安曲线** · [CSV](docs/gallery/data/synthetic_cv.csv)

| Origin | Minimal | Nature |
| :---: | :---: | :---: |
| [<img src="docs/gallery/origin/synthetic_cv.png" alt="Synthetic CV loops for samples A and B in acquisition order · Origin" width="260">](docs/gallery/origin/synthetic_cv.png) | [<img src="docs/gallery/minimal/synthetic_cv.png" alt="Synthetic CV loops for samples A and B in acquisition order · Minimal" width="260">](docs/gallery/minimal/synthetic_cv.png) | [<img src="docs/gallery/nature/synthetic_cv.png" alt="Synthetic CV loops for samples A and B in acquisition order · Nature" width="260">](docs/gallery/nature/synthetic_cv.png) |

> 使用 scientific-plotting 叠加两个样品的循环伏安曲线。按采集顺序连接正扫和反扫，电位轴注明元数据中的参比电极，在图注里写明扫描速率。

> Use scientific-plotting to overlay both CV scans in acquisition order. Label the potential axis with the reference electrode and include the scan rate from the metadata in the caption.

### 2. Nyquist plot

**电化学阻抗谱** · [CSV](docs/gallery/data/synthetic_eis.csv)

| Origin | Minimal | Nature |
| :---: | :---: | :---: |
| [<img src="docs/gallery/origin/synthetic_nyquist.png" alt="Synthetic Equal-scale Nyquist plot with data below the zero line · Origin" width="260">](docs/gallery/origin/synthetic_nyquist.png) | [<img src="docs/gallery/minimal/synthetic_nyquist.png" alt="Synthetic Equal-scale Nyquist plot with data below the zero line · Minimal" width="260">](docs/gallery/minimal/synthetic_nyquist.png) | [<img src="docs/gallery/nature/synthetic_nyquist.png" alt="Synthetic Equal-scale Nyquist plot with data below the zero line · Nature" width="260">](docs/gallery/nature/synthetic_nyquist.png) |

> 使用 scientific-plotting 比较两组 EIS。先核对虚部定义，再画 Z′ 为横轴、−Z″ 为纵轴的 Nyquist 散点图。两轴每 1 Ω 等长，保留零线以下的点。

> Use scientific-plotting to compare the two EIS datasets. Check the imaginary-column convention before plotting −Z″ against Z′. Use equal scales and keep points below zero.

### 3. Group comparison

**多组统计散点与中位数** · [CSV](docs/gallery/data/synthetic_groups.csv)

| Origin | Minimal | Nature |
| :---: | :---: | :---: |
| [<img src="docs/gallery/origin/synthetic_groups.png" alt="Synthetic Three groups of eight observations with median bars · Origin" width="260">](docs/gallery/origin/synthetic_groups.png) | [<img src="docs/gallery/minimal/synthetic_groups.png" alt="Synthetic Three groups of eight observations with median bars · Minimal" width="260">](docs/gallery/minimal/synthetic_groups.png) | [<img src="docs/gallery/nature/synthetic_groups.png" alt="Synthetic Three groups of eight observations with median bars · Nature" width="260">](docs/gallery/nature/synthetic_groups.png) |

> 使用 scientific-plotting 比较三组响应的分布。显示每个独立重复值，横向错开重叠的点，用短横线标出中位数，并在组名下标注样本量。

> Use scientific-plotting to show every replicate in the three groups. Spread points horizontally, mark each median with a short line, and label the sample sizes.

### 4. Screening heatmap

**温度与浓度筛选热图** · [CSV](docs/gallery/data/synthetic_screening.csv)

| Origin | Minimal | Nature |
| :---: | :---: | :---: |
| [<img src="docs/gallery/origin/synthetic_screening.png" alt="Synthetic Temperature by concentration heatmap with a cross for the missing cell · Origin" width="260">](docs/gallery/origin/synthetic_screening.png) | [<img src="docs/gallery/minimal/synthetic_screening.png" alt="Synthetic Temperature by concentration heatmap with a cross for the missing cell · Minimal" width="260">](docs/gallery/minimal/synthetic_screening.png) | [<img src="docs/gallery/nature/synthetic_screening.png" alt="Synthetic Temperature by concentration heatmap with a cross for the missing cell · Nature" width="260">](docs/gallery/nature/synthetic_screening.png) |

> 使用 scientific-plotting 画筛选热图。横轴为温度，纵轴为浓度，颜色表示响应电流。用灰底和 × 标出未测组合，保留缺失值，不做插值。

> Use scientific-plotting to map response current across temperature and concentration. Mark the unmeasured combination with a gray cell and a cross. Leave the missing value unfilled.

### 5. Ternary composition

**三元配方与响应** · [CSV](docs/gallery/data/synthetic_ternary.csv)

| Origin | Minimal | Nature |
| :---: | :---: | :---: |
| [<img src="docs/gallery/origin/synthetic_ternary.png" alt="Synthetic Ternary plot of 28 compositions colored by response current · Origin" width="260">](docs/gallery/origin/synthetic_ternary.png) | [<img src="docs/gallery/minimal/synthetic_ternary.png" alt="Synthetic Ternary plot of 28 compositions colored by response current · Minimal" width="260">](docs/gallery/minimal/synthetic_ternary.png) | [<img src="docs/gallery/nature/synthetic_ternary.png" alt="Synthetic Ternary plot of 28 compositions colored by response current · Nature" width="260">](docs/gallery/nature/synthetic_ternary.png) |

> 使用 scientific-plotting 检查 A、B、C 的摩尔分数是否非负且总和为 1。通过检查后画三元散点图，用颜色表示响应电流，只标出实际提供的配方。

> Use scientific-plotting to check that the three mole fractions are nonnegative and sum to one. Plot the supplied compositions on ternary axes and color each point by response current.

### 6. Stacked Raman spectra

**拉曼光谱堆叠图** · [CSV](docs/gallery/data/synthetic_raman.csv)

| Origin | Minimal | Nature |
| :---: | :---: | :---: |
| [<img src="docs/gallery/origin/synthetic_raman.png" alt="Synthetic Three Raman traces with labeled ends and vertical display offsets · Origin" width="260">](docs/gallery/origin/synthetic_raman.png) | [<img src="docs/gallery/minimal/synthetic_raman.png" alt="Synthetic Three Raman traces with labeled ends and vertical display offsets · Minimal" width="260">](docs/gallery/minimal/synthetic_raman.png) | [<img src="docs/gallery/nature/synthetic_raman.png" alt="Synthetic Three Raman traces with labeled ends and vertical display offsets · Nature" width="260">](docs/gallery/nature/synthetic_raman.png) |

> 使用 scientific-plotting 比较三条 Raman 光谱的峰位。相邻谱线在显示时纵向错开 1.1 a.u.，在右端标注样品名，图注写明偏移量，保留原始峰形。

> Use scientific-plotting to stack the three Raman spectra without smoothing. Offset successive traces by 1.1 a.u. for display, label their right ends, and state the offset in the caption.

### 7. Multipanel figure

**四面板论文组合图** · CSV × 4 · [CV](docs/gallery/data/synthetic_cv.csv) · [EIS](docs/gallery/data/synthetic_eis.csv) · [Groups](docs/gallery/data/synthetic_groups.csv) · [Screening](docs/gallery/data/synthetic_screening.csv)

| Origin | Minimal | Nature |
| :---: | :---: | :---: |
| [<img src="docs/gallery/origin/synthetic_multipanel.png" alt="Synthetic Four panels showing CV, Nyquist, replicate distributions and screening response · Origin" width="260">](docs/gallery/origin/synthetic_multipanel.png) | [<img src="docs/gallery/minimal/synthetic_multipanel.png" alt="Synthetic Four panels showing CV, Nyquist, replicate distributions and screening response · Minimal" width="260">](docs/gallery/minimal/synthetic_multipanel.png) | [<img src="docs/gallery/nature/synthetic_multipanel.png" alt="Synthetic Four panels showing CV, Nyquist, replicate distributions and screening response · Nature" width="260">](docs/gallery/nature/synthetic_multipanel.png) |

> 使用 scientific-plotting 将四份数据排成双栏 2 × 2 组合图。按 a–d 依次放 CV、Nyquist、组间比较和筛选热图。同一样品跨面板保持同色，保留阻抗等比例坐标和未测单元，输出 PNG、PDF、SVG 及分面图注。

> Use scientific-plotting to make a double-column 2 × 2 figure. Label CV, Nyquist, group comparison and screening panels a–d. Keep sample colors consistent, preserve the equal impedance scale and missing cell, and export PNG, PDF, SVG and a panel-by-panel caption.

[回到图库 · Back to gallery](#gallery) · [全部合成数据 · All synthetic inputs](docs/gallery/data)

## More scientific examples

**六种扩展图 · Synthetic case studies**　[Python 生成器](examples/domain_examples.py) · [数值和成图验收](tests/test_domains.py) · [复跑方法](docs/reproducibility.md)

[<img src="docs/synthetic-domains.png" alt="Synthetic battery capacity and Coulombic efficiency, LSV, DRT, XPS, PCA scores and feasible Pareto set" width="760">](docs/synthetic-domains.png)

| 面板 · Panel | 自然语言示例 · Example request |
| --- | --- |
| a · 电池循环 | 比较放电比容量和库仑效率。按同一循环的放电量除以充电量计算，两个面板共用循环轴，未测的循环保留断口。<br>Show discharge capacity and same-cycle Coulombic efficiency on aligned axes. Leave missing cycles open. |
| b · LSV | 按采集顺序画电流随电位的变化，注明已知的参比电极，保留局部峰。<br>Plot current against potential in acquisition order. Keep the local peak and the documented reference. |
| c · DRT | 这是已经计算好的 DRT，横轴是弛豫时间，纵轴按 ln τ 定义。请在对数时间轴上显示原始分布。<br>Show the supplied distribution per unit ln τ on a logarithmic relaxation-time axis. |
| d · XPS | 按结合能从高到低显示谱线，不平滑，不添加峰归属。<br>Show the spectrum from high to low binding energy, preserving the raw intensity and peak positions. |
| e · PCA | 比较四个量纲不同的指标。按样本标准差缩放，报告解释方差，并导出得分和载荷。<br>Standardize the four features, then report explained variance, scores and component vectors. |
| f · Pareto | 成本越低越好，比容量越高越好。只在可行配方中找非支配点，图中保留被排除的候选。<br>Minimize cost and maximize capacity among feasible candidates. Show the excluded observations separately. |

六个面板均由确定性的合成样例生成。模型判断图型和科学语义，Python 检查文件、数据及渲染。用户可以要求不同的图型或表现方式。The examples illustrate choices for known inputs. The reusable readers and exporters do not impose these charts on unrelated data.

## Install with the Skills CLI

Use Node.js 22.20 or later. From your project directory, run the interactive installer and select the agents you use. [Vercel Skills CLI reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)

```sh
npx skills add yoimiya-610/scientific-plotting-skill --skill scientific-plotting
```

To select several agents in one command, list their IDs after `--agent`.

```sh
npx skills add yoimiya-610/scientific-plotting-skill --skill scientific-plotting --agent codex claude-code opencode openclaw gemini-cli cursor --yes
```

The default is a project install. Add `--global` for a user-level install or `--copy` when your filesystem cannot create the links used by the installer. Use one installation scope per project when possible. Preview available skills and update project or global installations with the corresponding scope.

```sh
npx skills add yoimiya-610/scientific-plotting-skill --list
npx skills update scientific-plotting --project
npx skills update scientific-plotting --global
```

### Check skill discovery / 确认识别结果

Open the directory where you ran the installer. The checks below use project paths, relative to that directory. A successful installation verifies the files. To test an agent, ask it to inspect the bundled synthetic CSV and produce a figure using the Skill.

| Agent | Project location | How to check |
| --- | --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/` | Select `$scientific-plotting` from the skill picker. |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/` | Enter `/scientific-plotting` with a plotting request. |
| [OpenCode](https://opencode.ai/docs/skills/) | `.agents/skills/` | Ask the agent to load `scientific-plotting` and identify its `SKILL.md`. |
| [OpenClaw](https://docs.openclaw.ai/tools/skills) | `skills/` or `.agents/skills/` in its configured workspace | Run `openclaw skills info scientific-plotting --json`. Check the path and `eligible` flag. |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.agents/skills/` | Use `/skills list` in the session. |
| [Cursor](https://cursor.com/docs/context/skills) | `.agents/skills/` | Look for `scientific-plotting` in the agent's skill list. |

OpenClaw 使用自定义 `OPENCLAW_STATE_DIR` 时会跳过个人目录 `~/.agents/skills`。先核对实际工作区和当前配置的状态目录。可在该工作区安装，或将其受管目录 `<state>/skills/scientific-plotting` 链接到已审查的 Skill 源目录。保留已有同名入口，确认路径后再决定是否调整。[OpenClaw discovery rules](https://docs.openclaw.ai/tools/skills) · [Symlink settings](https://docs.openclaw.ai/tools/skills-config)

> 使用 scientific-plotting 检查技能自带的 `examples/synthetic_time_series.csv`，给我一张带单位的时间序列图和重跑脚本，输出到当前项目的新目录。

## Set up Python

Use Python 3.11 or newer. Install the Skill dependencies into your project's virtual environment. The package directory below is the Skills CLI project installation path. For a global or manual install, substitute the actual directory containing `SKILL.md`.

Linux or macOS

```sh
python3 -m venv .venv
./.venv/bin/python -m pip install -r .agents/skills/scientific-plotting/requirements.txt
```

Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .agents\skills\scientific-plotting\requirements.txt
```

## Use with an agent

Provide the data, the comparison or question, and any known units or measurement conventions. Specify a journal only when you need its requirements. Use `$scientific-plotting` in Codex, `/scientific-plotting` in Claude Code or Cursor, or ask the agent to use `scientific-plotting` by name in a compatible harness. Reload the session if its skill list was cached before installation.

> Use `scientific-plotting` to compare the samples in these CSV files. Choose a chart from the data and explain why. Export the figure, caption, and reproducible Python script. Flag any units or instrument conventions that need confirmation.

The workflow keeps CV scan points in acquisition order, checks the definition of the EIS imaginary column before drawing a standard Nyquist plot, and reports missing data and substantive transformations. Read the domain and integrity guidance for the relevant dataset. [Skill instructions and reference links](skills/scientific-plotting/SKILL.md)

## Custom styling / 自定义样式

> 上一张图只把 B 改成紫色，其他设置沿用。

复制 [项目样式示例](skills/scientific-plotting/examples/personal.mplstyle) 到自己的项目，按需修改后通过 `--style-override` 使用。命令行选项可以覆盖样式文件。所有选项放在构图文件和目标路径之后。

```sh
python .agents/skills/scientific-plotting/scripts/export_figure.py .agents/skills/scientific-plotting/examples/build_time_series.py output/synthetic_custom --preset minimal --style-override .agents/skills/scientific-plotting/examples/personal.mplstyle --colors "#28578A" "#9F375D" --width-mm 105 --height-mm 68 --dpi 300 --transparent
```

Choose a preset, pass a trusted local `.mplstyle` file, or describe a reference figure. Explicit CLI settings override the corresponding style values. Use `group_styles(..., overrides=...)` for per-sample changes and keep the same mapping across panels. The [Python example](skills/scientific-plotting/references/journal-guidelines.md) shows how to combine these options. Run the regression tests from a repository checkout with `python -m unittest discover -s tests -v`.

### Reuse your preferences / 记住项目偏好

> 保留蓝色的 A，把 B 改为紫色虚线。以后这个项目的图默认使用中文标签，另外保存一张透明背景 PNG。

Use `python .agents/skills/scientific-plotting/scripts/plot_utils.py --init-preferences scientific-plotting.json` in your project to create the [editable template](skills/scientific-plotting/examples/project-preferences.json). Existing files are preserved. Inspect the template before using it.

CLI 默认只读取当前目录的 `scientific-plotting.json`。单次参数优先。用 `--preferences 文件路径` 指定配置，`--no-preferences` 暂停加载。可保存颜色、具名样品样式、字体、尺寸、格式和语言提示。翻译标签由 Agent 或构图脚本完成。自动字体回退依赖本机已安装的字体。

Use `--report` for a companion JSON with fonts, axes, diagnostics and file hashes. Add `--strict` to stop publication on warnings or validation errors. Use `--auto-layout` when a legend or tick labels may be repositioned. Request an additional transparent PNG with `--also-transparent-png`. Always inspect rendered images and any deliberately zoomed axes.

## Run without an agent

With the virtual environment active, use the bundled synthetic data to check installation and export. The commands use forward slashes, which Python accepts on Windows.

```sh
python .agents/skills/scientific-plotting/scripts/inspect_data.py .agents/skills/scientific-plotting/examples/synthetic_time_series.csv
python .agents/skills/scientific-plotting/scripts/plot_utils.py --preset origin --column single
python .agents/skills/scientific-plotting/scripts/export_figure.py .agents/skills/scientific-plotting/examples/build_time_series.py output/synthetic_time_series
python .agents/skills/scientific-plotting/scripts/validate_figure.py output/synthetic_time_series.png output/synthetic_time_series.pdf output/synthetic_time_series.svg --width-mm 89 --height-mm 65 --dpi 600 --require-text
```

For your own figure, pass a trusted Python builder that defines `build_figure()` and returns a Matplotlib `Figure`. Pass raw input paths with `--protect` and add `--overwrite` only when regenerating known output files. The scientific workflow and Python interfaces also work without the Skills CLI. [Export and journal guidance](skills/scientific-plotting/references/journal-guidelines.md)

## Repository layout

The installable Skill lives in [skills/scientific-plotting](skills/scientific-plotting/). Its bundled time series supports the standalone CLI example. The [gallery images and synthetic inputs](docs/gallery/) live separately in this repository and can be downloaded for the prompts above.

## Reproducibility and quality / 复现与质量保障

从仓库根目录运行以下命令。仅安装 Skill 时，图库和测试不随安装包下载。

```sh
python -m pip install -r requirements.in -r tests/requirements.in
python -m unittest discover -s tests -v
python examples/rebuild_gallery.py --output output/gallery
python tests/verify_gallery.py output/gallery
python examples/domain_examples.py --output output/domains
```

The gallery build creates 21 regular figures in PNG, PDF and SVG, plus the style comparison. The verification command checks the numerical exports and replays the Origin delivery in a fresh folder. Use new output paths for a repeat run. See [reproduction notes and data diagnostics](docs/reproducibility.md) for the Python 3.11 lock, conventional input schemas, optional settings and platform limits.

[自然语言选图评估 · Agent evaluation](evals/README.md) · [持续集成 · CI](.github/workflows/tests.yml) · [版本记录 · Changelog](CHANGELOG.md) · [MIT License](LICENSE) © 2026 yoimiya-610
