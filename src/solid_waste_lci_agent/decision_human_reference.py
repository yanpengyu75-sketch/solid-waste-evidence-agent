from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


SHEET_NAME = "人工Reference"
HEADERS = [
    "序号",
    "论文ID",
    "DOI",
    "标题",
    "工艺族",
    "PDF文件路径",
    "科学问题",
    "决策类型",
    "决策题是否有效",
    "正确答案（选择/热点）",
    "正确排序（用 > 分隔）",
    "最优条件/极值",
    "结果指标/数值",
    "证据页码",
    "证据表/图/章节",
    "支持原句",
    "是否原始研究结果",
    "是否有引用他人/综述风险",
    "判断置信度",
    "标注状态",
    "备注",
]
VALIDITY_VALUES = {"有效", "无效", "不确定"}
YES_NO_UNCERTAIN = {"是", "否", "不确定"}
CONFIDENCE_VALUES = {"高", "中", "低"}
STATUS_VALUES = {"未开始", "进行中", "已完成"}


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _page(value: Any) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and float(value).is_integer():
        return int(value)
    match = re.search(r"\d+", _text(value))
    return int(match.group()) if match else None


def load_human_reference_rows(
    workbook_path: str | Path,
) -> list[dict[str, Any]]:
    workbook = load_workbook(
        workbook_path,
        read_only=True,
        data_only=False,
    )
    if SHEET_NAME not in workbook.sheetnames:
        raise ValueError(f"missing sheet: {SHEET_NAME}")
    sheet = workbook[SHEET_NAME]
    observed = [
        _text(sheet.cell(row=1, column=index).value)
        for index in range(1, len(HEADERS) + 1)
    ]
    if observed != HEADERS:
        raise ValueError("human Reference workbook headers changed")
    rows = []
    for row_index, values in enumerate(
        sheet.iter_rows(
            min_row=2,
            max_col=len(HEADERS),
            values_only=True,
        ),
        start=2,
    ):
        values = list(values)
        if not any(value not in (None, "") for value in values):
            continue
        row = dict(zip(HEADERS, values, strict=True))
        rows.append(
            {
                "row_number": row_index,
                "sequence": int(row["序号"]),
                "paper_id": _text(row["论文ID"]),
                "doi": _text(row["DOI"]),
                "title": _text(row["标题"]),
                "process_family": _text(row["工艺族"]),
                "source_path_absolute": _text(row["PDF文件路径"]),
                "scientific_question": _text(row["科学问题"]),
                "decision_type": _text(row["决策类型"]),
                "item_validity": _text(row["决策题是否有效"]),
                "reference_choice": _text(
                    row["正确答案（选择/热点）"]
                ),
                "reference_ranking": [
                    item.strip()
                    for item in re.split(
                        r"\s*(?:>|＞)\s*",
                        _text(row["正确排序（用 > 分隔）"]),
                    )
                    if item.strip()
                ],
                "reference_optimum_text": _text(
                    row["最优条件/极值"]
                ),
                "reported_metric_or_value": _text(
                    row["结果指标/数值"]
                ),
                "evidence_page": _page(row["证据页码"]),
                "evidence_locator": _text(
                    row["证据表/图/章节"]
                ),
                "evidence_quote": _text(row["支持原句"]),
                "source_is_original_result": _text(
                    row["是否原始研究结果"]
                ),
                "cited_or_review_risk": _text(
                    row["是否有引用他人/综述风险"]
                ),
                "confidence": _text(row["判断置信度"]),
                "annotation_status": _text(row["标注状态"]),
                "notes": _text(row["备注"]),
            }
        )
    return rows


def validate_human_reference_row(
    row: dict[str, Any],
) -> list[str]:
    issues = []
    prefix = f"row_{row['row_number']}:{row['paper_id']}"
    if row["item_validity"] not in VALIDITY_VALUES:
        issues.append(f"{prefix}:invalid_item_validity")
    if row["source_is_original_result"] not in YES_NO_UNCERTAIN:
        issues.append(f"{prefix}:invalid_original_result_value")
    if row["cited_or_review_risk"] not in YES_NO_UNCERTAIN:
        issues.append(f"{prefix}:invalid_citation_risk_value")
    if row["confidence"] not in CONFIDENCE_VALUES:
        issues.append(f"{prefix}:invalid_confidence")
    if row["annotation_status"] not in STATUS_VALUES:
        issues.append(f"{prefix}:invalid_annotation_status")
    if row["annotation_status"] != "已完成":
        issues.append(f"{prefix}:annotation_not_completed")
        return issues
    if row["item_validity"] == "有效":
        required_answer = {
            "top1_choice": bool(row["reference_choice"]),
            "hotspot": bool(row["reference_choice"]),
            "ranking": len(row["reference_ranking"]) >= 2,
            "optimum": bool(row["reference_optimum_text"]),
            "curve_extremum": bool(row["reference_optimum_text"]),
        }.get(row["decision_type"], False)
        if not required_answer:
            issues.append(f"{prefix}:required_answer_missing")
        if row["evidence_page"] is None:
            issues.append(f"{prefix}:evidence_page_missing")
        if not row["evidence_quote"]:
            issues.append(f"{prefix}:evidence_quote_missing")
    elif row["item_validity"] in {"无效", "不确定"}:
        if not row["notes"]:
            issues.append(f"{prefix}:invalid_or_uncertain_note_missing")
    return issues


def human_reference_payload(row: dict[str, Any]) -> dict[str, Any]:
    if row["decision_type"] in {"optimum", "curve_extremum"}:
        choice = row["reference_optimum_text"]
        if row["reported_metric_or_value"]:
            choice = (
                f"{choice}; {row['reported_metric_or_value']}"
                if choice
                else row["reported_metric_or_value"]
            )
    else:
        choice = row["reference_choice"]
    return {
        "paper_id": row["paper_id"],
        "doi": row["doi"],
        "scientific_question": row["scientific_question"],
        "decision_type": row["decision_type"],
        "item_validity": row["item_validity"],
        "reference_choice": choice,
        "reference_ranking": row["reference_ranking"],
        "reference_optimum_text": row["reference_optimum_text"],
        "reported_metric_or_value": row["reported_metric_or_value"],
        "evidence_page": row["evidence_page"],
        "evidence_locator": row["evidence_locator"],
        "evidence_quote": row["evidence_quote"],
        "source_is_original_result": row[
            "source_is_original_result"
        ],
        "cited_or_review_risk": row["cited_or_review_risk"],
        "confidence": row["confidence"],
        "notes": row["notes"],
        "reference_class": "single_expert_blinded_reference",
    }
