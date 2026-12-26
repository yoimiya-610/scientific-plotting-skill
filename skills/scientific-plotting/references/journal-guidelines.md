# 出版尺寸、环境与交付检查

通用 Origin-like 配置用单栏 89 mm、双栏 178 mm。按内容设置高度和分栏，单栏无法容纳图例或面板时用双栏。使用白底闭合边框、向内刻度、约 0.8–1.2 pt 边框、无网格或弱网格、Arial 或可用的 sans-serif。通用科学标签 9–11 pt、刻度和图例 8–10 pt、子图编号 10–12 pt 粗体小写、辅助文字 7–9 pt。线条约 1.2–1.8 pt，点型 3–5 pt，误差棒约 0.8–1 pt。

按变量使用定性、顺序、发散或周期色图。定性颜色同时配线型/点型。连续用 viridis、cividis、magma 等，发散色图仅用于有意义的中心。图例尽量无框，不遮挡数据。同一批统一色号、尺规与对齐方式。默认英文学术标签与图注，期刊或用户有指定时按其要求选择语言、字体、尺寸、分辨率和格式。

期刊规则需以具体期刊、稿件类型、主图或扩展数据图及提交阶段的官方页面为准。`nature.mplstyle` 是 Nature 主图起点，默认 89/183 mm、字体多数 5–7 pt、建议 170 mm 高度上限。保留可编辑文字，PDF 使用 TrueType，SVG 使用文本元素。预设不会代替出版社的当期要求。其他期刊以其指南覆盖必要配置。默认 600 DPI PNG、PDF、SVG，按需生成 TIFF。直接按要求尺寸渲染，记录栅格图元的原生分辨率。

参考 [Nature 图件尺寸、字体与可访问性](https://research-figure-guide.nature.com/figures/building-and-exporting-figure-panels/) 与 [Nature 技术规范](https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/)。

## 个人和项目偏好

- 用户可以选图型、语言、坐标范围、字体、颜色、线型、图例和版式，也可给参考图片或说“仅把 A 改成紫色”。按本次明确要求、已有项目约定、预设的顺序决定各属性。未指定时沿用科研默认值。若要求和目标期刊冲突，说明具体差异。需要两个版本时分别命名。
- 样式可以改变表达，不能修改观测。核查用户指定的范围是否截断有效值，局部放大须标明。对透明图同时在目标背景检查对比度。单色图用点型与线型区分。中文或混排标签用本机可用的中文字体并检查负号、上下标和希腊字母。保留用户要求的配色，必要时用符号、直接标注或分面改善区分度。
- `origin` 是默认四边框，`minimal` 去除上、右边框并使用淡网格，`nature` 是紧凑的投稿起点。预设都可以继续覆盖。样品颜色使用整个项目的样品顺序建立一次，子图从同一映射取值。可用项目文件保存用户希望复用的设置。交付时复制该文件并记录实际字体、样品映射、尺寸和格式，避免改动 Skill 自带文件。
- 优先在最终印刷尺度检查布局。密集点旁的中位线放在点下层。堆叠光谱可在右端直接标注。多个面板可将不同图例放在同一行的空白处，给字母留空间。热图的缺测格用独立标记和图注，避免网格盖住颜色。Nyquist 等比例优先于面板填满。

```python
from plot_utils import publication_style, figure_size, group_styles
from export_figure import export_figure
import matplotlib.pyplot as plt

# x, signal and source_paths come from the verified input.
with publication_style("minimal", colors=["#28578A", "#9F375D"],
                       style_override={"lines.linewidth": 1.6, "image.cmap": "viridis"}):
    groups = group_styles(["A", "B"], overrides={"B": {"marker": "D"}})
    fig, ax = plt.subplots(figsize=figure_size(width_mm=105, height_mm=68), layout="constrained")
    for name in groups:
        ax.plot(x, signal[name], label=name, **groups[name])
    ax.set(xlabel="Time (s)", ylabel="Potential (V)")
    ax.legend()
    export_figure(fig, "output/comparison", dpi=300, transparent=True,
                  protected_sources=source_paths)
    plt.close(fig)
```

仅在输入确认为时间和电位时使用上述轴名。对于不同数据，在构图脚本中设置匹配的标签和单位。命令行将选项放在构图文件和目标路径之后。

```sh
python scripts/export_figure.py examples/build_time_series.py output/synthetic_custom --preset minimal --style-override examples/personal.mplstyle --colors "#28578A" "#9F375D" --width-mm 105 --height-mm 68 --dpi 300 --transparent
```

可选 `--column single|double` 或 `--width-mm`。显式尺寸覆盖构图尺寸，未指定的方向沿用原图。默认样式文件中的 `savefig.dpi` 和 `savefig.transparent` 可由 `--dpi` 和 `--transparent` / `--no-transparent` 覆盖。按需重复 `--format`。自定义色序影响自动取色的曲线和 `group_styles`，构图代码显式指定的属性优先。自定义构图时在同一上下文内完成创建、绘制和导出。

## 环境与接口

用当前项目的 Python 3.11 或更新版本的虚拟环境，从 Skill 根目录的 `requirements.txt` 安装。基础绘图与默认格式验证可安装 `matplotlib pandas Pillow pypdf defusedxml`。可选 `SciencePlots` 用于基础样式，`mpltern` 用于三元投影，`openpyxl`/`xlrd` 读 Excel，`scipy` 读传统 MAT，`h5py` 读 HDF5。PCA、拟合或特定格式可按实际需要增加包并在项目中记录所用版本。[SciencePlots](https://github.com/garrettj403/SciencePlots) · [mpltern](https://pypi.org/project/mpltern/)

- `python <skill>/scripts/inspect_data.py <file> [<file> ...]` 输出 JSON，不写原数据。用 `--encoding`、`--delimiter`、`--header absent|present`、`--skiprows` 明确文本格式。Excel 同样支持 `--header` 和 `--skiprows`，按表报告表头判断。纯数字标题用 `--header present`，混合类型的无标题记录用 `--header absent`。默认把空字段当缺失，仪器哨兵值需根据文档按项目处理。Excel 默认报告所有工作表。`--dataset` 选择 MAT/HDF5 表或数组，`--json-key` 选择顶层键。XML 支持简单行记录，可指定 `--xml-row-tag`。`--help` 列出接口。复杂结构、带引用的 v7.3 MAT、二进制厂商格式先查格式规范，再使用相应解析器。记录工作表、数组地址、解析参数与行序。
- 在生成脚本中把 `<skill>/scripts` 加入 `sys.path`，调用 `publication_style('origin')`，在上下文内构图和导出。`figure_size('single', height_mm=65)` 返回英寸。用 `preset='nature'` 切换期刊宽度。`style_override` 接受本地可信 `.mplstyle` 或 rc 字典。使用 `layout='constrained'`，避免导出时用紧边界裁剪改变纸面尺寸。用 `group_styles` 固定组间映射，组合图用 `panel_letters`，自动字符只需覆盖数据面板。
- `export_figure(fig, dest, formats=('png','pdf','svg'), dpi=600, protected_sources=sources)` 接受无扩展名路径。默认拒绝覆盖已有图件。`overwrite=True` 仅用于同一任务的已知生成物。可指定 `tiff`。报告中附 `plot_metadata.json`。脚本引用用户保留的数据，并随交付复制所需自有助手及样式、写出依赖版本，避免重跑依赖另一台机器的绝对路径。
- `python <skill>/scripts/validate_figure.py <files> --dpi 600 --width-mm 89` 检查可读性、规格和一致性。构图后用 `audit_figure(fig)` 定位潜在裁切、缺标签等问题，也会提示相邻刻度文字重叠和图外文字。特殊坐标系可排除笛卡尔检查。打开导出的 PNG 和需要的矢量成品，检查布局、图例、重叠、颜色/灰阶识别、标签、缺失间断、面板对齐和期刊尺寸。验证器只报告部分机械检查，人工核实科学表达及出版可读性。

## 项目偏好、可读性与成套交付

CLI 默认只检查当前工作目录的 `scientific-plotting.json`。用 `--preferences path.json` 指定其他文件，`--no-preferences` 忽略当前配置。用户要求长期保存时，可在项目根目录运行下面的命令创建[模板](../examples/project-preferences.json)。已有文件会保留。

```sh
python <skill>/scripts/plot_utils.py --init-preferences scientific-plotting.json
python <skill>/scripts/plot_utils.py --preferences scientific-plotting.json
```

- 模板示范了中文与额外的透明 PNG。无配置时默认英文。可选 `preset`、`column` 或 `width_mm`、`height_mm`、`dpi`、`transparent`、`also_transparent_png`、`formats`、`font_fallback`、`language`、`colors`、`groups` 和 `rc`。JSON 只接受展示属性白名单，见[偏好读取器](../scripts/preferences.py)。可信的本地 Matplotlib 样式用 `--style-override`。私人配置和原始实验数据应留在项目本地。
- Python API 通过 `publication_style(preferences="scientific-plotting.json")` 显式加载。按预设、项目设置、当前样式覆盖、当前显式参数的顺序处理。样品的具名属性优先于自动色序，单次 `group_styles(..., overrides=...)` 可覆盖项目具名设置。项目设置不更改原值、单位、滤波或计算方法。若要求与期刊标准冲突，说明差异并按需要分开交付两个版本。
- `active_preferences().get("language", "en")` 是构图脚本可用的语言提示。由构图者翻译科学标签并复核物理量，通用 CLI 不会改写传入的标签。默认追加已安装且覆盖中文的字体及科学符号后备字体。缺字时选用已安装的合适字体并重跑，`--no-font-fallback` 可要求仅用指定字体。检查实际 PDF 和 SVG 在目标机器上的字体替换情况。
- `grayscale_conflicts(styles, encoding="scatter")` 检查白纸上亮度接近且点型相同的样品，折线用 `line`，点线共用可选 `both`。它仅为印刷预检。对容易混淆的系列可以改点型、在线尾直接标注或用 `fig, panels = facet_axes(samples)` 生成按样品标注的对齐面板。显式要求的颜色保留。
- `audit_figure(fig)` 检查字形、可见范围、部分线和散点的图例遮挡、标题及刻度。已确认的局部放大应记录轴限和隐藏点数。可用 `improve_layout(fig)` 或 `--auto-layout` 尝试移动遮挡的图例并旋转拥挤的横轴刻度，保留原始数据和范围。再次打开图件核对，不应自动移动用户指定的位置。
- CLI 的 `--report` 同步写入 `.plot.json`，记录实际字体、偏好、轴限、警告、指定保护输入及输出哈希。`--strict` 在检测到布局、渲染或文件问题时停止发布。可单独加 `--also-transparent-png`。导出前暂存所有格式，遇到可捕获的发布错误时恢复旧文件。若恢复失败，请根据错误中保留的备份路径核查。断电或进程被强制终止仍可能留下部分文件，推荐独立版本目录并避免并发写同名目标。
- 文件验证器按实际 PDF 裁剪框与页面交集核对可见尺寸，检查空白栅格图及显式隐藏或纯空白的 SVG 文本。复杂 SVG 样式、遮挡、字体替换和语义准确性仍须人工审阅。批量检查 JSON 和视觉审查结果应分开记录。
