# Scientific Plotting

An Agent Skill for choosing, rendering, and validating publication figures from scientific data. The agent chooses the chart from the scientific question and evidence. Python helpers inspect inputs and export reproducible PNG, PDF, and SVG figures. The default Origin-like style runs with Python and Matplotlib. [Agent Skills specification](https://agentskills.io/specification)

这是一个科研绘图 Skill。提供原始数据和想回答的科学问题，Agent 会检查数据、自主选图、出图并交付可重跑脚本。默认采用 Origin-like 样式，输出 600 DPI PNG、PDF 和 SVG。

## Scope / 适用范围

| 领域 / Area | 典型数据与图件 / Typical inputs and figures |
| --- | --- |
| 科研绘图 / Scientific plotting | 实验、模拟与模型数据 / Experimental, simulation, and model data. Group comparisons, error bars, and multipanel publication figures. |
| 电化学与电池 / Electrochemistry and batteries | CV、LSV、EIS、DRT，充放电曲线、循环寿命与库仑效率 / Charge–discharge curves, cycling, and coulombic efficiency. |
| 化学、材料与能源 / Chemistry, materials, and energy | Raman、FTIR、XPS、XRD，叠加谱图和样品对比 / Overlaid spectra and sample comparisons. |
| 高通量筛选 / High-throughput screening | 条件筛选、热图与三元组成图 / Parameter screening, heatmaps, and ternary plots. |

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

The publishable skill is `skills/scientific-plotting/`. It contains `SKILL.md`, runtime requirements, Python helpers, journal styles, references, and an explicitly synthetic sample. Keep local environments, experimental data, and rendered figures in your working project.
