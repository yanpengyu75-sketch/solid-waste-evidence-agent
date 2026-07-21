from __future__ import annotations

import csv
import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

from build_copper_slag_report_docx import (
    BLUE,
    DARK,
    GOLD,
    GRAY,
    GREEN,
    add_body,
    add_callout,
    add_page_field,
    add_table,
    make_heading_styles,
    set_run_font,
)


ROOT = Path(__file__).resolve().parents[1]
OUT = (
    ROOT
    / "reports"
    / "石墨尾矿陶瓷膜功能单位与寿命crossover验证_20260713.docx"
)
CHART = (
    ROOT
    / "results"
    / "graphite_membrane_functional_unit_crossover.png"
)


def add_bottom_rule(paragraph, color=BLUE, size="16"):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def main() -> None:
    summary = json.loads(
        (
            ROOT / "results/graphite_membrane_downstream_summary.json"
        ).read_text(encoding="utf-8")
    )
    extraction_path = (
        ROOT
        / "results/graphite_membrane_extraction_benchmark.json"
    )
    extraction = (
        json.loads(extraction_path.read_text(encoding="utf-8"))
        if extraction_path.exists()
        else None
    )
    cases = json.loads(
        (
            ROOT
            / "data/raw/public_cases/graphite_tailings_membrane_2026/gold.json"
        ).read_text(encoding="utf-8")
    )
    lifetime_rows = list(
        csv.DictReader(
            (
                ROOT
                / "results/graphite_membrane_lifetime_crossover.csv"
            ).open(encoding="utf-8")
        )
    )
    processing_rows = list(
        csv.DictReader(
            (
                ROOT
                / "results/graphite_membrane_processing_crossover.csv"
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
            "Industrial Solid Waste LCI Agent | Ceramic-membrane validation"
        ),
        size=8.5,
        color=GRAY,
    )
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_run_font(
        footer.add_run("2026-07-13  |  "),
        size=9,
        color=GRAY,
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
        paragraph.add_run("石墨尾矿陶瓷膜的功能单位与寿命 crossover"),
        size=22,
        bold=True,
        color="111111",
        east_asia="黑体",
    )
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(14)
    set_run_font(
        paragraph.add_run(
            "前景 LCI Agent MVP · 跨工艺应用验证"
        ),
        size=12.5,
        color=GRAY,
    )
    metadata = [
        (
            "公开案例",
            "Li et al. 2026, Chemical Engineering Journal 527, 171733",
        ),
        (
            "背景数据",
            "ecoinvent 3.9.1 / 3.10 累计 LCIA；CML v4.8 2016",
        ),
        (
            "功能单位",
            "1 m² 膜；1 m³ 截留率不低于 98% 的处理水",
        ),
        (
            "情景规模",
            "4 个配方；162 个参数组合；648 次配方评价",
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
    add_bottom_rule(rule)

    relative = summary["base_decisions_ecoinvent_3_10"][
        "relative_change"
    ]
    add_callout(
        doc,
        "本阶段结论",
        (
            "按 1 m² 膜制造影响评价时，47.06 wt% 固废配方 R1.24 的 "
            f"GWP 比 R3.63 低 {abs(relative['per_m2_high_waste_vs_reference_pct']['gwp100']):.2f}%；"
            "改用 1 m³ 合格处理水后，R1.24 的 GWP 反而高 "
            f"{relative['per_m3_high_waste_vs_reference_pct']['gwp100']:.2f}%。"
            "R1.24 需要约 11.24 倍寿命才能抵消通量差距。"
        ),
        fill="EAF1F8",
        color=BLUE,
    )

    doc.add_heading("1. 案例证据与数据冲突", level=1)
    add_body(
        doc,
        (
            "四个配方均在 1300 °C 条件下制备，以石墨尾矿和粉煤灰共同"
            "替代部分铝土矿。原文报告各配方的油截留率稳定在 98% 以上，"
            "因此可进入按处理水体积计算的短期筛选。清洗恢复率用于描述"
            "再生性能，但不能替代尚未报告的多周期寿命。"
        ),
    )
    add_table(
        doc,
        [
            "配方",
            "固废含量",
            "稳态通量",
            "Table 3 化学 FRR",
            "截留率下限",
        ],
        [
            [
                case["sample_code"].replace("GTCM-", ""),
                f"{case['total_waste_wt_pct']:.2f} wt%",
                f"{case['steady_flux_l_m2_h']:.2f}",
                f"{case['chemical_frr_pct']:.1f}%",
                f"{case['oil_rejection_lower_bound_pct']:.1f}%",
            ]
            for case in cases
        ],
        [1300, 1700, 2350, 2250, 1760],
        numeric_cols=(1, 2, 3, 4),
        font_size=8.3,
    )
    add_callout(
        doc,
        "原文内部不一致",
        (
            "摘要和方法写 200 mg/L，Table 3 写 1000 mg/L；Table 3 "
            "写 R3.61，而配方表及正文写 R3.63；Section 3.5 声称全部"
            "化学 FRR 不低于 90%，但由 Table 3 的 Jc/J0 计算得到约 "
            "90%、89%、88% 和 87%。Passport 同时保存两条证据路径。"
        ),
        fill="FFF6E6",
        color=GOLD,
    )
    if extraction is not None:
        doc.add_heading("1.1 模型抽取的下游一致性", level=2)
        add_body(
            doc,
            (
                "本次运行使用 Codex 已登录状态调用 "
                f"{extraction['model_id_from_codex_config']}，要求模型"
                "抽取 Table 1 配方、Table 3 通量和正文声明，但不允许"
                "模型自行计算 FRR 或消解冲突。表格数值进入同一确定性"
                "下游模型后，再与人工 gold 数据比较路线选择。"
            ),
        )
        lifetime_error = extraction[
            "lifetime_crossover_gwp_R1_24_vs_R3_63"
        ]["absolute_error"]
        add_table(
            doc,
            ["验证项", "结果", "用途"],
            [
                [
                    "配方与通量数值",
                    (
                        f"{extraction['numeric_field_exact']}/"
                        f"{extraction['numeric_field_total']} 精确匹配"
                    ),
                    "确认结构化数据进入模型",
                ],
                [
                    "来源冲突",
                    (
                        "3/3 检出"
                        if extraction["all_conflicts_detected"]
                        else "未全部检出"
                    ),
                    "浓度、样品编号和 FRR 不被静默合并",
                ],
                [
                    "功能单位排序",
                    (
                        "一致"
                        if extraction["downstream_decision"][
                            "decision_exact"
                        ]
                        else "不一致"
                    ),
                    "1 m² 选择 R1.24；1 m³ 选择 R3.63",
                ],
                [
                    "R1.24 寿命门槛",
                    (
                        f"绝对误差 {float(lifetime_error):.3g}"
                        if lifetime_error is not None
                        else "未计算"
                    ),
                    "验证抽取误差是否改变 crossover",
                ],
            ],
            [2200, 2350, 4810],
            numeric_cols=(1,),
            font_size=8.1,
        )
        add_callout(
            doc,
            "解释边界",
            (
                "这是单篇结构化转录文本的链路验证，不代表跨期刊 PDF、"
                "图表或补充材料的泛化能力。其作用是证明模型输出没有"
                "改变下游排序和寿命阈值，而不是把 100% 字段匹配作为"
                "论文的主要结果。"
            ),
            fill="F4F6F9",
            color=DARK,
        )

    doc.add_heading("2. 功能单位改变配方排序", level=1)
    base_decisions = summary[
        "base_decisions_ecoinvent_3_10"
    ]
    add_body(
        doc,
        (
            "制造阶段以 4.5 kg/m² 支撑体、0.8 kWh/kg 烧结电耗和"
            "固废上游 cut-off 为基准。1 m³ 处理水情景将制造影响按"
            "稳态通量和 1000 h 假设寿命摊销，并加入 1 bar、70% 泵效率"
            "对应的理想水力电耗。"
        ),
    )
    add_table(
        doc,
        ["指标", "1 m² 最低影响配方", "1 m³ 最低影响配方", "排序反转"],
        [
            [
                label,
                base_decisions["lowest_impact_per_m2"][impact_key]
                .replace("GTCM-", "")
                .replace("-1300C", ""),
                base_decisions["lowest_impact_per_m3"][impact_key]
                .replace("GTCM-", "")
                .replace("-1300C", ""),
                (
                    "是"
                    if base_decisions[
                        "functional_unit_ranking_reversal"
                    ][impact_key]
                    else "否"
                ),
            ]
            for impact_key, label in [
                ("gwp100", "GWP100"),
                ("adp_fossil", "ADP fossil"),
                ("htp_inf", "HTP"),
                ("adp_elements", "ADP elements"),
            ]
        ],
        [1880, 2500, 2500, 2480],
        numeric_cols=(1, 2, 3),
    )

    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(3)
    paragraph.add_run().add_picture(
        str(CHART), width=Inches(6.35)
    )
    caption = doc.add_paragraph()
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_after = Pt(8)
    set_run_font(
        caption.add_run(
            "图1｜制造功能单位、处理水功能单位及寿命补偿之间的配方排序变化。"
        ),
        size=8.5,
        color=GRAY,
        italic=True,
    )

    doc.add_heading("3. 哪些不确定性会改变结论", level=1)
    processing_310 = [
        row
        for row in processing_rows
        if row["database_version"] == "ecoinvent_3_10"
        and row["candidate_mix_id"] == "GTCM-R1.24-1300C"
    ]
    add_body(
        doc,
        (
            "高固废配方在 1 m² 功能单位下的优势很小，因此对固废筛分、"
            "破碎和磨细电耗敏感。以下阈值表示 R1.24 与 R3.63 的制造"
            "影响相等；超过阈值后，增加固废掺量不再带来该指标的净收益。"
        ),
    )
    add_table(
        doc,
        ["指标", "预处理电耗阈值", "0.1 kWh/kg 情景"],
        [
            [
                {
                    "gwp100": "GWP100",
                    "adp_fossil": "ADP fossil",
                    "htp_inf": "HTP",
                    "adp_elements": "ADP elements",
                }[row["impact_key"]],
                (
                    f"{float(row['break_even_waste_processing_kwh_per_kg_waste']):.4f} "
                    "kWh/kg waste"
                ),
                "超过阈值，R3.63 更低",
            ]
            for row in processing_310
        ],
        [2050, 3150, 4160],
        numeric_cols=(1,),
    )
    sensitivity = summary["sensitivity"]
    add_callout(
        doc,
        "因子情景结果",
        (
            f"在 {sensitivity['factorial_scenarios']} 个参数组合中，1 m² "
            "GWP 排序有 54 个情景选择 R1.24、108 个情景选择 R3.63；"
            "差异完全由 0、0.1 和 0.2 kWh/kg 的预处理电耗设定触发。"
            "按 1 m³ 处理水评价时，四类指标在全部 162 个情景中均选择 "
            "R3.63。"
        ),
        fill="EDF7F1",
        color=GREEN,
    )

    doc.add_heading("4. 寿命需要补偿多少通量差距", level=1)
    lifetime_310 = [
        row
        for row in lifetime_rows
        if row["database_version"] == "ecoinvent_3_10"
    ]
    lifetime_by_candidate = {}
    for row in lifetime_310:
        lifetime_by_candidate.setdefault(
            row["candidate_mix_id"], {}
        )[row["impact_key"]] = float(
            row["required_candidate_lifetime_ratio"]
        )
    add_table(
        doc,
        ["候选配方", "GWP寿命倍数", "四指标范围", "若R3.63寿命为1000 h"],
        [
            [
                candidate.replace("GTCM-", "").replace("-1300C", ""),
                f"{values['gwp100']:.2f}×",
                (
                    f"{min(values.values()):.2f}–"
                    f"{max(values.values()):.2f}×"
                ),
                f"{values['gwp100'] * 1000:,.0f} h",
            ]
            for candidate, values in lifetime_by_candidate.items()
        ],
        [1800, 2100, 2350, 3110],
        numeric_cols=(1, 2, 3),
    )
    add_body(
        doc,
        (
            "寿命倍数并不是预测值，而是待实验验证的门槛。现有论文只报告"
            "一次污染—清洗循环，无法证明 R1.24 的服役寿命达到 R3.63 "
            "的 11 倍。因此，当前证据不支持用“最大固废掺量”替代"
            "按处理能力归一化的环境比较。"
        ),
    )

    doc.add_heading("5. 环境热点与模型边界", level=1)
    hotspots = summary["reference_hotspots_ecoinvent_3_10"]
    add_table(
        doc,
        ["指标", "1 m² 最大热点", "占比", "1 m³ 最大热点", "占比"],
        [
            [
                label,
                (
                    "烧结电力"
                    if data["per_m2_largest_hotspot"]
                    == "electricity_cn_medium_voltage"
                    else "玉米淀粉造孔剂"
                ),
                f"{data['per_m2_largest_hotspot_share_pct']:.1f}%",
                "理想水力泵送",
                f"{data['per_m3_largest_hotspot_share_pct']:.1f}%",
            ]
            for impact_key, label in [
                ("gwp100", "GWP100"),
                ("adp_fossil", "ADP fossil"),
                ("htp_inf", "HTP"),
                ("adp_elements", "ADP elements"),
            ]
            for data in [hotspots[impact_key]]
        ],
        [1500, 2300, 1250, 2600, 1710],
        numeric_cols=(2, 4),
        font_size=8.3,
    )
    add_body(
        doc,
        (
            "R3.63 的 1 m³ GWP 中，理想泵送占约 89.7%。该数值用于定义"
            "最低水力需求，不等同于实际膜组件、循环泵和辅助设备电耗。"
            "因为四个配方采用相同压力，泵送项主要影响绝对值；真正改变"
            "配方排序的是稳态通量及其对应的单位寿命处理量。"
        ),
    )

    doc.add_heading("6. 下一步验证", level=1)
    add_table(
        doc,
        ["优先级", "需要补充的证据", "对应的论文问题"],
        [
            [
                "1",
                "至少 10–20 次污染—清洗循环的通量、截留率和失效判据",
                "实测寿命是否跨越 1.62×、3.66× 和 11.24× 门槛",
            ],
            [
                "2",
                "石墨尾矿与粉煤灰筛分、破碎、磨细的工业电耗",
                "实际值是否超过约 0.031 kWh/kg 的 GWP crossover",
            ],
            [
                "3",
                "乙醇、PVA、清洗剂、成型、抛光和组件装配清单",
                "补齐后是否改变热点及 1 m³ 排序",
            ],
            [
                "4",
                "Supplementary Information 与作者确认",
                "核对 200/1000 mg/L、R3.61/R3.63 和 FRR 冲突",
            ],
        ],
        [1000, 4140, 4220],
        numeric_cols=(0,),
        font_size=8.0,
    )
    doc.add_heading("参考来源", level=1)
    add_body(
        doc,
        (
            "Li, L. et al. Preparation and application of ceramic "
            "membranes incorporating graphite tailings for oil "
            "wastewater treatment. Chemical Engineering Journal 527, "
            "171733 (2026). DOI: 10.1016/j.cej.2025.171733."
        ),
        after=2,
    )
    add_body(
        doc,
        (
            "背景因子来自用户提供的 ecoinvent 3.9.1 和 3.10 Cut-off "
            "Cumulative LCIA 工作簿，采用 CML v4.8 2016 no LT 指标。"
        ),
        after=2,
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
