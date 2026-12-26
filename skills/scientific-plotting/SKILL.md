---
name: scientific-plotting
license: MIT
description: 科研绘图与科学数据可视化（scientific plotting）。从实验、模拟或模型数据自主选图，使用 Python 生成、验证并导出可复现的论文图件。适用于通用科研数据，尤其是电化学（electrochemistry，CV、LSV、EIS、DRT）、电池循环、化学与材料光谱、能源数据和高通量筛选。也可检查已有科研图的科学表达和出版质量。
---

# 科研数据绘图

1. 从用户附件、指定路径或项目 `input/` 定位数据和实验元信息。用 `scripts/inspect_data.py` 盘点表、变量、顺序线索和质量统计，再读表头、样品说明及代表性原始记录。确认单位、参比、符号、样品和重复的层级，以及观测、模型、预测和模拟的身份。重点核对编号、长小数、时间戳、公式状态、删失标记和缺口，读取约定见[科研诚信](references/scientific-integrity.md)。未知信息保留原字段或注明未知。只有会直接影响科学正确性的歧义需要询问，可先完成明确的部分。
2. 先读用户的科学问题、选图和视觉偏好。按明确要求或参考图实现，未指定的部分再比较合理候选并自主决定。按需读[选图与领域惯例](references/chart-selection.md)。CV、LSV、EIS、DRT 或电池数据先读[电化学](references/electrochemistry.md)，保持 CV 扫描顺序，依据列定义处理阻抗虚部符号。对统计或转换逐项记录来源、依据和参数，原件保持不变。目标期刊或特定交付要求见[投稿与导出](references/journal-guidelines.md)。
3. 在当前项目隔离环境中编写并执行针对数据的 Python 脚本。通过 `scripts/plot_utils.py` 的 `publication_style` 和 `figure_size` 使用统一样式，优先 Matplotlib 和可用的 SciencePlots `no-latex`。依赖见 [requirements.txt](requirements.txt)，接口见[投稿与导出](references/journal-guidelines.md)。默认英文标签和 `origin` 样式。按用户要求调整语言、颜色、字体、画幅、点线、图例和输出，支持局部修改、参考图与项目 `.mplstyle`。项目偏好见当前目录的 `scientific-plotting.json`。以本次明确要求为先，仅在用户要求记住时写入项目文件，不改公共预设。要求与投稿规范冲突时说明差异。科学含义、单位、数据完整性不随样式改变。
4. 用 `scripts/export_figure.py` 按约定导出，默认 PNG（600 DPI）、PDF、SVG。在最终尺寸调用 `audit_figure`，处理缺字、遮挡和截断提示，核对图、派生表、图注和实际样本数一致。用 `scripts/validate_figure.py` 检查成品，并实际打开导出物检查符号、数据路径、图例、色彩、裁切及最终尺寸的可读性。修正后重渲染，记录视觉检查范围。交付图件、图注（默认英文）、可重新运行的 Python 脚本及所需样式和依赖版本、元数据和简明报告。有实质性处理时同步交付可追溯的派生数据。

脚本和样式路径相对于本 Skill。每批记录输入路径及哈希、数据类别、选图理由、变量与单位、质量局限、处理方法与参数、实际样式和用户覆盖项、图件路径和重跑命令。使用同一项目的样品颜色映射。Python 输出适用于没有 OriginPro 的环境。仅在明确要求且具备可用 Origin 接口时交付原生 OPJU。
