# 出版尺寸、环境与交付检查

通用 Origin-like 配置用单栏 89 mm、双栏 178 mm。按内容设置高度和分栏，单栏无法容纳图例或面板时用双栏。使用白底闭合边框、向内刻度、约 0.8–1.2 pt 边框、无网格或弱网格、Arial 或可用的 sans-serif。通用科学标签 9–11 pt、刻度和图例 8–10 pt、子图编号 10–12 pt 粗体小写、辅助文字 7–9 pt。线条约 1.2–1.8 pt，点型 3–5 pt，误差棒约 0.8–1 pt。

按变量使用定性、顺序、发散或周期色图。定性颜色同时配线型/点型。连续用 viridis、cividis、magma 等，发散色图仅用于有意义的中心。图例尽量无框，不遮挡数据。同一批统一色号、尺规与对齐方式。默认英文学术标签与图注，期刊或用户有指定时按其要求选择语言、字体、尺寸、分辨率和格式。

期刊规则需以具体期刊、稿件类型、主图或扩展数据图及提交阶段的官方页面为准。`nature.mplstyle` 是 Nature 主图起点，默认 89/183 mm、字体多数 5–7 pt、建议 170 mm 高度上限。保留可编辑文字，PDF 使用 TrueType，SVG 使用文本元素。预设不会代替出版社的当期要求。其他期刊以其指南覆盖必要配置。默认 600 DPI PNG、PDF、SVG，按需生成 TIFF。直接按要求尺寸渲染，记录栅格图元的原生分辨率。

参考 [Nature 图件尺寸、字体与可访问性](https://research-figure-guide.nature.com/figures/building-and-exporting-figure-panels/) 与 [Nature 技术规范](https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/)。

## 环境与接口

用当前项目的 Python 3.11 或更新版本的虚拟环境，从 Skill 根目录的 `requirements.txt` 安装。基础绘图与默认格式验证可安装 `matplotlib pandas Pillow pypdf defusedxml`。可选 `SciencePlots` 用于基础样式，`mpltern` 用于三元投影，`openpyxl`/`xlrd` 读 Excel，`scipy` 读传统 MAT，`h5py` 读 HDF5。PCA、拟合或特定格式可按实际需要增加包并在项目中记录所用版本。[SciencePlots](https://github.com/garrettj403/SciencePlots) · [mpltern](https://pypi.org/project/mpltern/)

- `python <skill>/scripts/inspect_data.py <file> [<file> ...]` 输出 JSON，不写原数据。用 `--encoding`、`--delimiter`、`--header absent|present`、`--skiprows` 明确文本格式。默认把空字段当缺失，仪器哨兵值需根据文档按项目处理。Excel 默认报告所有工作表。`--dataset` 选择 MAT/HDF5 表或数组，`--json-key` 选择顶层键。XML 支持简单行记录，可指定 `--xml-row-tag`。`--help` 列出接口。复杂结构、带引用的 v7.3 MAT、二进制厂商格式先查格式规范，再使用相应解析器。记录工作表、数组地址、解析参数与行序。
- 在生成脚本中把 `<skill>/scripts` 加入 `sys.path`，调用 `publication_style('origin')`，在上下文内构图和导出。`figure_size('single', height_mm=65)` 返回英寸。用 `preset='nature'` 切换期刊宽度。`style_override` 接受本地可信 `.mplstyle` 或 rc 字典。使用 `layout='constrained'`，避免导出时用紧边界裁剪改变纸面尺寸。用 `group_styles` 固定组间映射，组合图用 `panel_letters`，自动字符只需覆盖数据面板。
- `export_figure(fig, dest, formats=('png','pdf','svg'), dpi=600, protected_sources=sources)` 接受无扩展名路径。默认拒绝覆盖已有图件。`overwrite=True` 仅用于同一任务的已知生成物。可指定 `tiff`。报告中附 `plot_metadata.json`。脚本引用用户保留的数据，并随交付复制所需自有助手及样式、写出依赖版本，避免重跑依赖另一台机器的绝对路径。
- `python <skill>/scripts/validate_figure.py <files> --dpi 600 --width-mm 89` 检查可读性、规格和一致性。构图后用 `audit_figure(fig)` 定位潜在裁切、缺标签等问题，特殊坐标系可排除笛卡尔检查。打开导出的 PNG 和需要的矢量成品，检查布局、图例、重叠、颜色/灰阶识别、标签、缺失间断、面板对齐和期刊尺寸。验证器只报告部分机械检查，人工核实科学表达及出版可读性。
