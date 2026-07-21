from __future__ import annotations

import csv
import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = (
    ROOT
    / "reports"
    / "铜渣性能约束与多指标验证阶段报告_20260713.docx"
)
CHART = (
    ROOT
    / "results"
    / "copper_slag_performance_multiimpact_crossover.png"
)

BLUE = "2F5597"
DARK = "1F3A5F"
GRAY = "666666"
LIGHT = "E8EEF5"
VERY_LIGHT = "F4F6F9"
WHITE = "FFFFFF"
BORDER = "C9D2DE"
GREEN = "2E6B4E"
GOLD = "8A5A00"
RED = "8C2F39"


def rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def set_run_font(
    run,
    *,
    size: float = 10.5,
    bold: bool = False,
    color: str = "000000",
    italic: bool = False,
    east_asia: str = "宋体",
):
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = rgb(color)


def set_cell_margins(
    cell, top=80, start=120, bottom=80, end=120
):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in [
        ("top", top),
        ("start", start),
        ("bottom", bottom),
        ("end", end),
    ]:
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def shade_cell(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_table_borders(table, color=BORDER, size="6"):
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in (
        "top",
        "left",
        "bottom",
        "right",
        "insideH",
        "insideV",
    ):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), size)
        node.set(qn("w:color"), color)


def set_table_geometry(table, widths):
    total = sum(widths)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(total))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), "120")
    tbl_ind.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    node = OxmlElement("w:tblHeader")
    node.set(qn("w:val"), "true")
    tr_pr.append(node)


def prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def add_table(
    doc,
    headers,
    rows,
    widths,
    *,
    numeric_cols=(),
    font_size=8.6,
):
    table = doc.add_table(rows=1, cols=len(headers))
    set_table_borders(table)
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        shade_cell(cell, BLUE)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        set_run_font(
            paragraph.add_run(str(header)),
            size=8.8,
            bold=True,
            color=WHITE,
            east_asia="黑体",
        )
    repeat_header(table.rows[0])
    prevent_row_split(table.rows[0])
    for row_index, row in enumerate(rows):
        cells = table.add_row().cells
        prevent_row_split(table.rows[-1])
        if row_index % 2:
            for cell in cells:
                shade_cell(cell, "F8FAFC")
        for index, value in enumerate(row):
            paragraph = cells[index].paragraphs[0]
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER
                if index in numeric_cols
                else WD_ALIGN_PARAGRAPH.LEFT
            )
            paragraph.paragraph_format.space_before = Pt(0)
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.05
            set_run_font(
                paragraph.add_run(str(value)), size=font_size
            )
    set_table_geometry(table, widths)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(2)
    return table


def add_body(doc, text: str, *, after=6):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(after)
    paragraph.paragraph_format.line_spacing = 1.10
    set_run_font(paragraph.add_run(text))
    return paragraph


def add_callout(
    doc,
    label: str,
    text: str,
    *,
    fill=VERY_LIGHT,
    color=DARK,
):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.left_indent = Inches(0.12)
    paragraph.paragraph_format.right_indent = Inches(0.12)
    paragraph.paragraph_format.space_before = Pt(5)
    paragraph.paragraph_format.space_after = Pt(10)
    paragraph.paragraph_format.line_spacing = 1.12
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)
    p_bdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), "18")
    left.set(qn("w:color"), color)
    p_bdr.append(left)
    p_pr.append(p_bdr)
    set_run_font(
        paragraph.add_run(label + " "),
        bold=True,
        color=color,
        east_asia="黑体",
    )
    set_run_font(paragraph.add_run(text), color="222222")
    return paragraph


def add_page_field(paragraph):
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instruction)
    run._r.append(end)
    set_run_font(run, size=9, color=GRAY)


def make_heading_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10
    for name, size, color, before, after in [
        ("Heading 1", 16, BLUE, 16, 8),
        ("Heading 2", 13, BLUE, 12, 6),
        ("Heading 3", 12, DARK, 8, 4),
    ]:
        style = doc.styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = rgb(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True


def main():
    summary = json.loads(
        (ROOT / "results/copper_slag_downstream_summary.json").read_text()
    )
    extraction = json.loads(
        (
            ROOT
            / "results/copper_slag_performance_extraction_benchmark.json"
        ).read_text()
    )
    cases = json.loads(
        (
            ROOT
            / "data/raw/public_cases/copper_slag_performance_2023/gold.json"
        ).read_text()
    )
    crossover = list(
        csv.DictReader(
            (
                ROOT
                / "results/copper_slag_crossover_thresholds.csv"
            ).open(encoding="utf-8")
        )
    )

    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)
    make_heading_styles(doc)

    header = section.header.paragraphs[0]
    header.paragraph_format.space_after = Pt(0)
    set_run_font(
        header.add_run(
            "Industrial Solid Waste LCI Agent | Copper-slag validation"
        ),
        size=8.5,
        color=GRAY,
    )
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_run_font(
        footer.add_run("2026-07-13  |  "), size=9, color=GRAY
    )
    add_page_field(footer)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(16)
    paragraph.paragraph_format.space_after = Pt(4)
    set_run_font(
        paragraph.add_run("阶段技术报告"),
        size=10,
        bold=True,
        color=BLUE,
        east_asia="黑体",
    )
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(5)
    set_run_font(
        paragraph.add_run("铜渣混凝土的性能约束与多指标验证"),
        size=23,
        bold=True,
        color="111111",
        east_asia="黑体",
    )
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(14)
    set_run_font(
        paragraph.add_run(
            "前景 LCI Agent MVP · 路线排序、负担转移与 crossover"
        ),
        size=12.5,
        color=GRAY,
    )
    metadata = [
        (
            "公开案例",
            "De Pedro et al. 2023；Silva et al. 2023",
        ),
        (
            "背景数据",
            "ecoinvent 3.9.1 / 3.10 累计 LCIA；CML v4.8 2016",
        ),
        (
            "功能单位",
            "1 m³ 满足规定性能条件的混凝土",
        ),
        (
            "当前状态",
            "数据链路、模型调用、性能筛选和多指标计算均已运行",
        ),
    ]
    for label, value in metadata:
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(2)
        set_run_font(
            paragraph.add_run(label + "："),
            size=9.5,
            bold=True,
            color=DARK,
            east_asia="黑体",
        )
        set_run_font(paragraph.add_run(value), size=9.5)
    rule = doc.add_paragraph()
    rule.paragraph_format.space_before = Pt(8)
    rule.paragraph_format.space_after = Pt(8)
    p_pr = rule._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "16")
    bottom.set(qn("w:color"), BLUE)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)

    add_callout(
        doc,
        "本阶段结论",
        (
            "忽略性能时，30 vol% 铜渣具有最低 GWP；加入 28 d "
            "强度和耐久性条件后，选择变为 10 vol%。在论文报告的 "
            "0.85% 经济分配下，GWP 与化石资源消耗下降，但人类毒性和 "
            "金属资源耗竭上升。路线选择因此由“最大替代率”转为由性能和 "
            "分配阈值共同决定。"
        ),
        fill="EAF1F8",
        color=BLUE,
    )

    doc.add_heading("1. 证据链与案例边界", level=1)
    add_body(
        doc,
        (
            "De Pedro 案例的铜渣按水泥质量分数替代，提供 cradle-to-gate "
            "边界、运输距离、回收排放和经济分配假设；Silva 案例按水泥"
            "体积替代，提供实测强度和耐久性数据。两个 replacement basis "
            "不能互换。当前 Passport 将其分别保存为 mass 和 volume，"
            "避免模型把 10 vol% 误写成 10 wt%。"
        ),
    )
    add_table(
        doc,
        ["案例", "替代基准", "主要数据", "仍未报告"],
        [
            [
                "De Pedro 2023",
                "mass",
                "16组设计配方；40/25 km运输；0.85%经济分配",
                "对应配方的实测抗压强度；工业处理电耗",
            ],
            [
                "Silva 2023",
                "volume",
                "4组配方；7–118 d强度；吸水率、孔隙率",
                "运输距离；破碎与磨细电耗；LCA分配规则",
            ],
        ],
        [1650, 1100, 3320, 3290],
        numeric_cols=(1,),
    )
    add_body(
        doc,
        (
            "Silva 的 Figure 5 已从出版商 PDF 图像中数字化为 20 个强度点。"
            "用正文明确报告的 28 d 和 118 d 端点校准后，最大绝对偏差为 "
            "0.04 MPa；保存的不确定度为 ±0.15 MPa。"
        ),
    )

    doc.add_heading("2. Agent 数据进入模型的验证", level=1)
    add_body(
        doc,
        (
            "模型通过 Codex App 已登录状态执行结构化抽取，不需要把 API "
            "密钥写入项目。输入包括 Silva 的配方、数字化强度和耐久性表，"
            "输出要求同时识别 replacement basis 与 crushing/milling。"
        ),
    )
    add_table(
        doc,
        ["指标", "结果", "解释"],
        [
            [
                "数值字段",
                (
                    f"{extraction['numeric_field_exact']}/"
                    f"{extraction['numeric_field_total']} 精确匹配"
                ),
                "4行 × 12个数值字段",
            ],
            [
                "替代基准",
                (
                    "正确"
                    if extraction["replacement_basis_exact"]
                    else "错误"
                ),
                "识别为 volume，没有转换成 mass",
            ],
            [
                "处理步骤",
                (
                    "正确"
                    if extraction["process_requirements_exact"]
                    else "错误"
                ),
                "crushing=True；milling=True",
            ],
        ],
        [1800, 2100, 5460],
        numeric_cols=(1,),
    )
    add_callout(
        doc,
        "使用边界",
        (
            "该结果只是干净文本和已数字化图表的 smoke test，不能作为"
            "跨文献抽取泛化性能。论文中的主要验证仍是后续路线选择是否"
            "改变，而不是字段准确率本身。"
        ),
        fill="FFF6E6",
        color=GOLD,
    )

    doc.add_heading("3. 源论文结果的重建", level=1)
    reproduction = summary["source_reproduction"]
    add_body(
        doc,
        (
            "使用 ecoinvent 3.10 的 CML 累计因子、De Pedro 报告的运输"
            "和 0.85% 经济分配，对 20.7 MPa、15% 质量替代配方进行重建。"
            "模型得到的 GWP 降幅与原文接近，说明材料流、运输与分配接口"
            "没有发生量纲或符号错误。"
        ),
    )
    add_table(
        doc,
        ["比较项", "GWP降幅", "差异"],
        [
            [
                "De Pedro 原文",
                f"{reproduction['source_reported_gwp_reduction_pct']:.2f}%",
                "Phase 1，1 m³混凝土",
            ],
            [
                "本地重建",
                f"{reproduction['reconstructed_gwp_reduction_pct']:.2f}%",
                (
                    f"{reproduction['absolute_difference_percentage_points']:.2f}"
                    " 个百分点"
                ),
            ],
        ],
        [3000, 1800, 4560],
        numeric_cols=(1,),
    )
    doc.add_heading("3.1 边界与符号处理", level=2)
    add_table(
        doc,
        ["规则", "本次处理"],
        [
            [
                "铜渣市场参考量为 −1 kg",
                "只在明确的 treatment-service 正负号情景中调用，不作为普通材料因子",
            ],
            [
                "经济分配",
                "由确定性情景参数设为 0.85%，不交给模型自行判断",
            ],
            [
                "回收直接排放",
                "35.345 g CO₂/kg slag 只进入 GWP；其余排放因介质未报告而不做毒性表征",
            ],
            [
                "数据库版本",
                "3.10 为主结果，3.9.1 用于定性方向和阈值稳健性",
            ],
        ],
        [2780, 6580],
        font_size=8.1,
    )

    doc.add_page_break()
    doc.add_heading("4. 性能约束改变路线选择", level=1)
    decision = summary[
        "performance_constrained_decisions_ecoinvent_3_10"
    ]
    add_table(
        doc,
        ["筛选条件", "最低GWP配方", "含义"],
        [
            [
                "不加性能条件",
                decision["unconstrained"]["best_any_mix"],
                "最大替代率 30 vol%",
            ],
            [
                "28 d ≥25 MPa",
                decision["28d_strength_ge_25"]["best_any_mix"],
                "选择降为 10 vol%",
            ],
            [
                "28 d ≥25 + 吸水≤10 + 孔隙≤20",
                decision[
                    "28d_strength_ge_25_absorption_le_10_voids_le_20"
                ]["best_any_mix"],
                "仍为 10 vol%",
            ],
            [
                "118 d ≥25 MPa",
                decision["118d_strength_ge_25"]["best_any_mix"],
                "长期养护可放宽到 20 vol%",
            ],
            [
                "118 d ≥25 + 耐久性",
                decision[
                    "118d_strength_ge_25_absorption_le_10_voids_le_20"
                ]["best_any_mix"],
                "耐久性再次限制为 10 vol%",
            ],
        ],
        [3830, 2200, 3330],
        numeric_cols=(1,),
        font_size=8.0,
    )
    add_body(
        doc,
        (
            "因此，本案例的主要应用验证不是“铜渣替代水泥会减碳”，而是"
            "同一组公开配方在不同功能要求下会给出不同的最优替代率。"
            "如果模型只按单位体积 GWP 排序，会选择 28 d 强度不足且孔隙率"
            "较高的 30 vol% 配方。"
        ),
    )

    doc.add_heading("5. 多指标负担转移", level=1)
    changes = summary[
        "relative_change_pct_reported_economic_allocation_ecoinvent_3_10"
    ]
    add_table(
        doc,
        ["配方", "GWP100", "ADP fossil", "HTP", "ADP elements"],
        [
            [
                f"{case['replacement_volume_pct']} vol%",
                f"{changes[case['mix_id']]['gwp100']:+.2f}%",
                f"{changes[case['mix_id']]['adp_fossil']:+.2f}%",
                f"{changes[case['mix_id']]['htp_inf']:+.2f}%",
                f"{changes[case['mix_id']]['adp_elements']:+.2f}%",
            ]
            for case in cases[1:]
        ],
        [1750, 1500, 1800, 1500, 2810],
        numeric_cols=(1, 2, 3, 4),
    )
    add_body(
        doc,
        (
            "ecoinvent 3.9.1 与 3.10 均给出相同的定性方向：GWP 和化石"
            "资源耗竭下降，人类毒性与金属资源耗竭上升。数据库版本会改变"
            "幅度，但没有改变负担转移的方向。"
        ),
    )
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(3)
    paragraph.add_run().add_picture(str(CHART), width=Inches(6.35))
    caption = doc.add_paragraph()
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_after = Pt(8)
    set_run_font(
        caption.add_run(
            "图1｜性能约束、多指标负担转移及 10 vol% 配方的分配阈值。"
        ),
        size=8.5,
        color=GRAY,
        italic=True,
    )

    doc.add_heading("6. Crossover 识别", level=1)
    rows_10 = [
        row
        for row in crossover
        if row["database_version"] == "ecoinvent_3_10"
        and row["mix_id"] == "SILVA2023_CS10"
    ]
    impact_names = {
        "gwp100": "GWP100",
        "adp_fossil": "ADP fossil",
        "htp_inf": "HTP",
        "adp_elements": "ADP elements",
    }
    add_table(
        doc,
        ["指标", "分配阈值", "0.85%所在区间", "加工/运输阈值"],
        [
            [
                impact_names[row["impact_key"]],
                (
                    f"{float(row['break_even_copper_allocation_fraction']) * 100:.3f}%"
                ),
                (
                    "阈值以下：仍有环境优势"
                    if 0.0085
                    < float(
                        row[
                            "break_even_copper_allocation_fraction"
                        ]
                    )
                    else "阈值以上：发生负担反转"
                ),
                (
                    (
                        f"{float(row['break_even_processing_kwh_per_kg']):.2f} "
                        "kWh/kg；"
                        f"{float(row['break_even_slag_transport_km']):,.0f} km"
                    )
                    if row["break_even_processing_kwh_per_kg"]
                    else "在0.85%分配时已反转"
                ),
            ]
            for row in rows_10
        ],
        [1550, 1600, 3220, 2990],
        numeric_cols=(1,),
    )
    add_callout(
        doc,
        "关键发现",
        (
            "0.85% 同时低于 GWP（18.486%）与 ADP fossil（8.079%）阈值，"
            "却高于 HTP（0.289%）和 ADP elements（0.051%）阈值。"
            "这解释了为何同一分配规则会在不同环境指标上产生相反结论。"
        ),
        fill="EDF7F1",
        color=GREEN,
    )

    doc.add_heading("7. 尚需补充的数据与下一步", level=1)
    add_body(
        doc,
        (
            "当前已经完成一个可用于论文结果部分的应用验证原型，但还不能"
            "把 Silva 案例写成地点特定的完整 LCA。下一步优先补充能够直接"
            "缩小不确定区间的数据，而不是继续增加更多软件模块。"
        ),
    )
    add_table(
        doc,
        ["优先级", "需要的数据", "取得后可回答的问题"],
        [
            [
                "1",
                "铜渣破碎与磨细的工业电耗（kWh/t）",
                "实际电耗是否接近 0.80 kWh/kg 的 GWP 阈值",
            ],
            [
                "2",
                "铜渣、水泥与搅拌站的真实运输距离",
                "将转移情景替换为地点特定物流；验证远低于约4,863 km阈值",
            ],
            [
                "3",
                "铜渣回收排放的介质归属和重金属释放数据",
                "把当前未计入的直接 HTP/生态毒性纳入同一模型",
            ],
            [
                "4",
                "第二个非混凝土工艺族的性能—LCI联合数据",
                "验证 Passport 和 crossover 是否跨工艺迁移",
            ],
        ],
        [850, 3650, 4860],
        numeric_cols=(0,),
    )
    add_body(
        doc,
        (
            "在缺少第1–3项数据时，论文应把结果表述为可审计的前景筛查和"
            "阈值分析，不应宣称完成了铜渣供应链的完整 LCA。"
        ),
    )

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(8)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.0
    set_run_font(
        paragraph.add_run("来源："),
        size=8.2,
        bold=True,
        color=DARK,
        east_asia="黑体",
    )
    set_run_font(
        paragraph.add_run(
            "De Pedro et al., Buildings 13, 746, "
            "doi:10.3390/buildings13030746；Silva et al., Materials 16, "
            "6677, doi:10.3390/ma16206677；ecoinvent 3.9.1/3.10 "
            "cut-off cumulative LCIA，CML v4.8 2016 no LT。"
        ),
        size=8.2,
        color=GRAY,
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
