from __future__ import annotations

import csv
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from solid_waste_lci_agent.claim_agent import (
    _build_prompt,
    _claim_batch_schema,
)
from solid_waste_lci_agent.formal_baselines import direct_answer_schema
from solid_waste_lci_agent.generic_schema import DocumentArtifact


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "supplementary_information_v1"
MACHINE_DIR = OUTPUT_DIR / "supplementary_machine_readable"
DOCX_PATH = OUTPUT_DIR / "Supplementary_Information_v1.docx"

FONT = "Times New Roman"
INK = "111111"
MUTED = "666666"
LIGHT = "E9EEF3"

TITLE = (
    "Supplementary Information for: An auditable language-model benchmark "
    "reveals a gap between reported results and computational reuse in "
    "solid-waste valorization"
)
AUTHOR = "Pengyu Yan"
AFFILIATION = "Heilongjiang University of Science and Technology"
EMAIL = "yanpengyu75@gmail.com"


def read_json(path: str | Path) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def read_csv(path: str | Path) -> list[dict[str, str]]:
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields: list[str] = []
    for row in rows:
        for field in row:
            if field not in fields:
                fields.append(field)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=fields,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: (
                        json.dumps(value, ensure_ascii=False, sort_keys=True)
                        if isinstance(value, (dict, list))
                        else value
                    )
                    for key, value in row.items()
                }
            )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def set_run_font(
    run,
    *,
    size: float,
    bold: bool = False,
    italic: bool = False,
    color: str = INK,
    font: str = FONT,
) -> None:
    run.font.name = font
    rpr = run._element.get_or_add_rPr()
    rpr.rFonts.set(qn("w:ascii"), font)
    rpr.rFonts.set(qn("w:hAnsi"), font)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for node in (begin, instruction, separate, text, end):
        run._r.append(node)
    set_run_font(run, size=9, color=MUTED)


def configure_styles(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Inches(0.8)
    section.bottom_margin = Inches(0.8)
    section.left_margin = Inches(0.85)
    section.right_margin = Inches(0.85)
    section.header_distance = Inches(0.49)
    section.footer_distance = Inches(0.49)

    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal._element.rPr.rFonts.set(qn("w:ascii"), FONT)
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
    normal.font.size = Pt(10.5)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.18

    for style_name, size, before, after in (
        ("Heading 1", 15, 14, 6),
        ("Heading 2", 12, 12, 4),
        ("Heading 3", 10.5, 8, 3),
    ):
        style = doc.styles[style_name]
        style.font.name = FONT
        style._element.rPr.rFonts.set(qn("w:ascii"), FONT)
        style._element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(INK)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
    add_page_number(section.footer.paragraphs[0])


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=70, start=90, bottom=70, end=90) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (
        ("top", top),
        ("start", start),
        ("bottom", bottom),
        ("end", end),
    ):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_widths(table, widths: list[float]) -> None:
    table.autofit = False
    width_twips = [round(width * 1440) for width in widths]

    table_properties = table._tbl.tblPr
    table_width = table_properties.find(qn("w:tblW"))
    if table_width is None:
        table_width = OxmlElement("w:tblW")
        table_properties.append(table_width)
    table_width.set(qn("w:w"), str(sum(width_twips)))
    table_width.set(qn("w:type"), "dxa")

    table_layout = table_properties.find(qn("w:tblLayout"))
    if table_layout is None:
        table_layout = OxmlElement("w:tblLayout")
        table_properties.append(table_layout)
    table_layout.set(qn("w:type"), "fixed")

    table_grid = table._tbl.tblGrid
    for grid_column in list(table_grid):
        table_grid.remove(grid_column)
    for width in width_twips:
        grid_column = OxmlElement("w:gridCol")
        grid_column.set(qn("w:w"), str(width))
        table_grid.append(grid_column)

    for row in table.rows:
        for index, width in enumerate(width_twips):
            cell = row.cells[index]
            cell.width = Inches(widths[index])
            cell_properties = cell._tc.get_or_add_tcPr()
            cell_width = cell_properties.find(qn("w:tcW"))
            if cell_width is None:
                cell_width = OxmlElement("w:tcW")
                cell_properties.append(cell_width)
            cell_width.set(qn("w:w"), str(width))
            cell_width.set(qn("w:type"), "dxa")


def add_table(
    doc: Document,
    headers: list[str],
    rows: list[list[Any]],
    widths: list[float],
) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = str(header)
        shade_cell(cell, LIGHT)
    for values in rows:
        cells = table.add_row().cells
        for index, value in enumerate(values):
            cells[index].text = "" if value is None else str(value)
    set_table_widths(table, widths)
    for row_index, row in enumerate(table.rows):
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 1.0
                for run in paragraph.runs:
                    set_run_font(
                        run,
                        size=8.2,
                        bold=row_index == 0,
                    )
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def add_body(doc: Document, text: str, *, italic: bool = False) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.widow_control = True
    run = paragraph.add_run(text)
    set_run_font(run, size=10.5, italic=italic)


def add_code_block(doc: Document, text: str) -> None:
    for block in text.strip().split("\n\n"):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.left_indent = Inches(0.16)
        paragraph.paragraph_format.right_indent = Inches(0.16)
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.paragraph_format.line_spacing = 1.0
        p_pr = paragraph._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "F3F4F6")
        p_pr.append(shd)
        run = paragraph.add_run(block)
        set_run_font(run, size=7.7, font="Courier New")


def collect_claim_tables(
    inputs: list[dict[str, str]],
    batch_audit: dict[str, Any],
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    input_by_id = {row["paper_id"]: row for row in inputs}
    status_by_id = {
        row["paper_id"]: row["status"] for row in batch_audit["papers"]
    }
    claims: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []
    conditions: list[dict[str, Any]] = []
    for paper in batch_audit["papers"]:
        claims_path = paper.get("claims_path")
        readiness_path = paper.get("readiness_path")
        if not claims_path or not readiness_path:
            continue
        extracted = read_json(claims_path)
        readiness = read_json(readiness_path)
        readiness_by_id = {row["claim_id"]: row for row in readiness}
        meta = input_by_id[paper["paper_id"]]
        for item in extracted["claims"]:
            gate = readiness_by_id[item["claim_id"]]
            outcome = item.get("reported_outcome") or {}
            evidence = outcome.get("evidence") or {}
            comparator = item.get("comparator") or {}
            row = {
                "paper_id": paper["paper_id"],
                "doi": meta["doi"],
                "title": meta["title"],
                "process_family": meta["process_family"],
                "scientific_question": meta["scientific_question"],
                "run_status": status_by_id[paper["paper_id"]],
                "claim_id": item["claim_id"],
                "comparative": item["comparative"],
                "claim_text": (item.get("claim_text") or {}).get("value"),
                "material_or_waste_stream": (
                    item.get("material_or_waste_stream") or {}
                ).get("value"),
                "valorization_route": (
                    item.get("valorization_route") or {}
                ).get("value"),
                "outcome_kind": outcome.get("kind"),
                "outcome_values_json": outcome.get("values"),
                "unit_or_type": outcome.get("unit_or_type"),
                "reference_basis": outcome.get("basis"),
                "outcome_page": evidence.get("page"),
                "outcome_locator": evidence.get("locator"),
                "table_or_figure": evidence.get("table_or_figure"),
                "outcome_quote": evidence.get("quote"),
                "outcome_quote_verified": evidence.get("verified"),
                "conditions_status": item.get("conditions_status"),
                "condition_count": len(item.get("reported_conditions") or []),
                "comparator_status": comparator.get("status"),
                "comparator_value": comparator.get("value"),
                "reconstruction_reference": item.get(
                    "reconstruction_reference"
                ),
                "required_reconstruction_inputs_complete": item.get(
                    "required_reconstruction_inputs_complete"
                ),
                "boundary_status": item.get("boundary_status"),
                "uncertainty_status": item.get("uncertainty_status"),
                "available_stressors_json": item.get("available_stressors"),
                "unresolved_conflicts_json": item.get(
                    "unresolved_conflicts"
                ),
                "readiness_state": gate["readiness_state"],
                "accepted_for_reconstruction": gate[
                    "accepted_for_reconstruction"
                ],
                "accepted_for_decision_stress_test": gate[
                    "accepted_for_decision_stress_test"
                ],
                "blockers_json": gate["blockers"],
                "review_items_json": gate["review_items"],
            }
            claims.append(row)
            for blocker in gate["blockers"]:
                blockers.append(
                    {
                        "paper_id": paper["paper_id"],
                        "claim_id": item["claim_id"],
                        "process_family": meta["process_family"],
                        "blocker": blocker,
                    }
                )
            for index, condition in enumerate(
                item.get("reported_conditions") or [],
                start=1,
            ):
                ev = condition.get("evidence") or {}
                conditions.append(
                    {
                        "paper_id": paper["paper_id"],
                        "claim_id": item["claim_id"],
                        "condition_index": index,
                        "condition_name": condition.get("name"),
                        "condition_value": condition.get("value"),
                        "condition_unit": condition.get("unit"),
                        "condition_basis": condition.get("basis"),
                        "page": ev.get("page"),
                        "locator": ev.get("locator"),
                        "quote": ev.get("quote"),
                        "quote_verified": ev.get("verified"),
                    }
                )
    return claims, blockers, conditions


def write_prompts_and_schemas() -> None:
    prompt_dir = MACHINE_DIR / "prompts"
    schema_dir = MACHINE_DIR / "schemas"
    config_dir = MACHINE_DIR / "configs"
    audit_dir = MACHINE_DIR / "audits"
    for directory in (prompt_dir, schema_dir, config_dir, audit_dir):
        directory.mkdir(parents=True, exist_ok=True)

    dummy = DocumentArtifact(
        document_id="doc_<source_sha256_prefix>",
        source_path="<verified_article.pdf>",
        source_name="<verified_article.pdf>",
        media_type="application/pdf",
        sha256="0" * 64,
        pages=[],
        char_count=0,
        scanned_pdf_suspected=False,
    )
    system, user = _build_prompt(
        dummy,
        "<QUERY_CONDITIONED_PAGE_TEXT_WITH_PAGE_MARKERS>",
        scientific_question="<FROZEN_SCIENTIFIC_QUESTION>",
        max_claims=5,
    )
    (prompt_dir / "agent_system_prompt.txt").write_text(
        system + "\n",
        encoding="utf-8",
    )
    (prompt_dir / "agent_user_prompt_template.txt").write_text(
        user + "\n",
        encoding="utf-8",
    )
    direct_system = (
        "Answer the supplied scientific question from the supplied article. "
        "Return one best explicitly reported answer. Do not calculate, infer, "
        "average, harmonize units, or inspect any external source. If the "
        "answer is not explicit, abstain. A range must contain exactly two "
        "endpoints. Provide one contiguous verbatim supporting quote and its "
        "page number. Do not assess independent reconstructibility, evidence "
        "readiness, system boundaries, or decision robustness."
    )
    (prompt_dir / "direct_llm_system_prompt.txt").write_text(
        direct_system + "\n",
        encoding="utf-8",
    )
    (prompt_dir / "direct_llm_user_prompt_template.txt").write_text(
        "SCIENTIFIC_QUESTION: <FROZEN_SCIENTIFIC_QUESTION>\n\n"
        "ARTICLE:\n<QUERY_CONDITIONED_PAGE_TEXT_WITH_PAGE_MARKERS>\n",
        encoding="utf-8",
    )
    (prompt_dir / "keyword_rule_definition.txt").write_text(
        "Deterministic question-token and numeric-sentence retrieval. "
        "No language model, provisional anchor, process-specific schema, "
        "readiness gate or Agent output is available to the rule baseline.\n",
        encoding="utf-8",
    )
    (schema_dir / "quantitative_claim_batch_schema.json").write_text(
        json.dumps(
            _claim_batch_schema(),
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    (schema_dir / "direct_answer_schema.json").write_text(
        json.dumps(
            direct_answer_schema(),
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    for source in (
        "configs/evidence_readiness_contract_v1.json",
        "configs/evidence_readiness_robustness_study_v3.json",
        "configs/evidence_readiness_formal_agent_run_v1.json",
        "configs/evidence_readiness_formal_baselines_v1.json",
        "configs/evidence_readiness_reference_subset_v1.json",
        "configs/evidence_readiness_single_expert_reference_v1.json",
    ):
        shutil.copy2(ROOT / source, config_dir / Path(source).name)
    for source in (
        "results/evidence_readiness_v3/discovery_audit.json",
        "results/evidence_readiness_v3/formal_retrieval_audit.json",
        "results/evidence_readiness_v3/formal_question_uniqueness_precheck.json",
        "results/evidence_readiness_v3/formal_agent_input_freeze_audit.json",
        "results/evidence_readiness_v3/formal_agent_batch_run_audit.json",
        "results/evidence_readiness_v3/formal_baseline_batch_run_audit.json",
        "results/evidence_readiness_v3/single_expert_reference_audit.json",
        "results/evidence_readiness_v3/exploratory_reference_statistics.json",
        "results/evidence_readiness_v3/formal_reference_final_gate.json",
        "results/evidence_readiness_v3/paper_claim_gate.json",
        "results/decision_preservation_v1/decision_machine_provisional_evaluation_v2_final20.json",
    ):
        shutil.copy2(ROOT / source, audit_dir / Path(source).name)


def build_machine_package() -> dict[str, Any]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    MACHINE_DIR.mkdir(parents=True, exist_ok=True)
    inputs = read_csv(
        "data/corpus/evidence_readiness_v3/formal_agent_input_manifest.csv"
    )
    verified = read_csv(
        "data/corpus/evidence_readiness_v3/formal_verified_manifest.csv"
    )
    batch = read_json(
        "results/evidence_readiness_v3/formal_agent_batch_run_audit.json"
    )
    claims, blockers, conditions = collect_claim_tables(inputs, batch)
    reference = read_json(
        "results/evidence_readiness_v3/single_expert_reference_audit.json"
    )
    decisions = read_json(
        "results/decision_preservation_v1/"
        "decision_machine_provisional_evaluation_v2_final20.json"
    )
    discovery = read_csv(
        "data/corpus/discovery/evidence_readiness_v3/candidate_manifest.csv"
    )
    queries = []
    seen = set()
    for row in discovery:
        key = (row["process_family"], row["query"])
        if key not in seen:
            seen.add(key)
            queries.append(
                {
                    "process_family": row["process_family"],
                    "openalex_query": row["query"],
                    "metadata_target_count": 50,
                }
            )

    write_csv(MACHINE_DIR / "process_family_queries.csv", queries)
    write_csv(MACHINE_DIR / "verified_fulltexts_101.csv", verified)
    write_csv(MACHINE_DIR / "formal_agent_inputs_33.csv", inputs)
    write_csv(MACHINE_DIR / "quantitative_claims_37.csv", claims)
    write_csv(MACHINE_DIR / "claim_blockers_long.csv", blockers)
    write_csv(MACHINE_DIR / "claim_conditions_long.csv", conditions)
    write_csv(
        MACHINE_DIR / "exploratory_reference_item_results.csv",
        reference["details"],
    )
    write_csv(
        MACHINE_DIR / "decision_diagnostics_item_results.csv",
        decisions["details"],
    )
    for source in sorted(
        (ROOT / "outputs" / "paper_results_v1" / "source_data").glob("*.csv")
    ):
        shutil.copy2(source, MACHINE_DIR / source.name)
    write_prompts_and_schemas()
    readme = (
        "# Supplementary machine-readable package\n\n"
        "This directory contains only derived tables, prompts, schemas, "
        "configuration files and audit summaries used in the manuscript. "
        "Publisher PDFs and licensed background databases are not "
        "redistributed. Relative source paths in the tables identify the "
        "frozen local study layout; SHA-256 values permit verification of a "
        "lawfully obtained copy.\n\n"
        "The 20-paper Reference is a single-expert, blinded, "
        "post-checkpoint exploratory fixed subset. The decision anchors are "
        "machine-provisional and are not Gold labels. No file in this package "
        "supports a claim of universal solid-waste coverage, fully automated "
        "LCA or confirmatory Agent superiority.\n"
    )
    (MACHINE_DIR / "README.md").write_text(readme, encoding="utf-8")
    return {
        "queries": queries,
        "verified": verified,
        "inputs": inputs,
        "batch": batch,
        "claims": claims,
        "blockers": blockers,
        "conditions": conditions,
        "reference": reference,
        "decisions": decisions,
    }


def add_title(doc: Document) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(5)
    run = paragraph.add_run(TITLE)
    set_run_font(run, size=16, bold=True)
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run(AUTHOR)
    set_run_font(run, size=10.5, bold=True)
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run(AFFILIATION)
    set_run_font(run, size=10)
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(8)
    run = paragraph.add_run(f"Corresponding author: {EMAIL}")
    set_run_font(run, size=10, italic=True, color=MUTED)
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(10)
    run = paragraph.add_run(
        "This file includes Supplementary Methods, Supplementary Notes, "
        "Supplementary Tables and a description of the accompanying "
        "machine-readable files."
    )
    set_run_font(run, size=10, italic=True, color=MUTED)


def add_contents(doc: Document) -> None:
    doc.add_heading("Contents", level=1)
    entries = [
        "Supplementary Methods 1–13",
        "Supplementary Notes 1–4",
        "Supplementary Tables S1–S8",
        "Machine-readable Supplementary Data description",
        "Supplementary References",
    ]
    for entry in entries:
        paragraph = doc.add_paragraph(style="List Bullet")
        run = paragraph.add_run(entry)
        set_run_font(run, size=10.5)


def add_methods(doc: Document, data: dict[str, Any]) -> None:
    doc.add_heading("Supplementary Methods", level=1)
    sections = [
        (
            "Supplementary Method 1. Study object and claim boundary",
            "The evaluation unit was a paper–claim pair. The common object "
            "was a quantitative or comparative outcome linked to its material "
            "or waste stream, valorization route, unit or quantitative type, "
            "reference basis, reported conditions and source evidence. The "
            "contract did not attempt to define every process variable used "
            "in cementitious materials, thermochemical conversion, leaching, "
            "battery recovery, polymer recycling or separation materials.",
        ),
        (
            "Supplementary Method 2. Metadata discovery",
            "OpenAlex metadata discovery was stratified across six process "
            "families, with 50 DOI-bearing journal records targeted per "
            "family. The resulting 300 records formed a search frame only. "
            "They were not treated as 300 formally eligible experimental "
            "studies, a Gold set or a population prevalence estimate.",
        ),
        (
            "Supplementary Method 3. Frozen retrieval and PDF validation",
            "The primary retrieval manifest contained 166 records and the "
            "reserve order was frozen before download outcomes were observed. "
            "A file was accepted as a verified PDF only after byte-signature, "
            "non-trivial size, SHA-256 and parse checks. HTTP blocking, an "
            "HTML response and retrieval exhaustion were retained separately "
            "from paywall status or scientific eligibility. Across the frozen "
            "sequence, 189 records were attempted and 101 PDFs were verified "
            "and parsed.",
        ),
        (
            "Supplementary Method 4. Question construction",
            "One scientific question was constructed for each candidate paper "
            "before the tested Agent run. It identified the material or "
            "product, route and metric without revealing the answer. The "
            "question-construction output also retained a contiguous source "
            "quotation and semantic keywords. The stored numerical answer was "
            "marked machine_provisional_not_gold and was not visible to the "
            "tested Agent or baselines.",
        ),
        (
            "Supplementary Method 5. Semantic uniqueness precheck",
            "A question entered the frozen Agent input only when the retained "
            "quotation occurred in the PDF, the required semantic keywords "
            "linked the question and quotation, and the resulting signature "
            "did not identify multiple incompatible numeric candidates. "
            "Thirty-three of 101 verified full texts passed this precheck. "
            "This selection improves target identifiability but enriches the "
            "set for machine-identifiable scalar and range questions.",
        ),
        (
            "Supplementary Method 6. Document ingestion and page selection",
            "PyMuPDF extracted text page by page. The runtime retained page "
            "markers and the source SHA-256. When a paper exceeded 50,000 "
            "source characters, a deterministic question-conditioned score "
            "selected pages using question terms and result-related terms. "
            "The selected pages and character count were written to each run "
            "audit.",
        ),
        (
            "Supplementary Method 7. Agent isolation",
            "Each tested Agent call received only query-conditioned article "
            "text, the frozen scientific question and max_claims=5. It could "
            "not read the question packet, provisional answer, human "
            "Reference, baseline outputs, Gold directories or previous run "
            "outputs. The model identifier was gpt-5.6-terra with low "
            "reasoning effort, temperature 0, one retry and four workers.",
        ),
        (
            "Supplementary Method 8. Evidence verification",
            "Every accepted claim component included a page, locator and "
            "contiguous quotation. Unicode compatibility normalization, soft-"
            "hyphen removal, dehyphenation and whitespace folding were applied "
            "before exact source matching. A wrong page could be corrected "
            "only if the quotation occurred on exactly one other page. This "
            "test verifies source occurrence, not semantic sufficiency.",
        ),
        (
            "Supplementary Method 9. Deterministic readiness gate",
            "The language model did not assign the final readiness state. A "
            "reconstructible claim required verified claim text and outcome, "
            "material and route, a non-empty unit or type, reference basis, "
            "reported or inapplicable conditions, a reconstruction reference, "
            "complete required inputs and no unresolved conflict. Comparative "
            "decision readiness additionally required a comparator, boundary "
            "status and at least one source-reported stressor.",
        ),
        (
            "Supplementary Method 10. Automated baselines",
            "The direct-LLM baseline used the same model, article, question "
            "and page selector, but returned one answer without the full "
            "claim schema or readiness gate. The keyword baseline used "
            "deterministic question-token and numeric-sentence retrieval. "
            "Quote verification was applied after generation for all methods.",
        ),
        (
            "Supplementary Method 11. Single-expert Reference",
            "One blinded domain expert completed a Reference for 20 of the 33 "
            "frozen items without seeing Agent outputs, baseline outputs or "
            "provisional anchors. Because the 20-item stopping decision "
            "occurred after inspection of the first ten completed rows, the "
            "subset was classified as post-checkpoint exploratory rather than "
            "confirmatory. No second annotator, inter-annotator agreement or "
            "adjudication procedure was claimed.",
        ),
        (
            "Supplementary Method 12. Decision diagnostics",
            "A separate fixed set of 20 questions contained top-choice, "
            "optimum, ranking, curve-extremum and hotspot tasks. Coverage, "
            "needs-review rate, quote verification and pairwise output "
            "disagreement were measured. Machine-provisional anchor agreement "
            "was retained as a diagnostic only and was not reported as formal "
            "decision accuracy.",
        ),
        (
            "Supplementary Method 13. Statistical analysis",
            "Primary-value agreement and unsupported-answer proportions in "
            "the exploratory Reference were summarized with two-sided Wilson "
            "95% confidence intervals. Paired correctness used an exact "
            "two-sided McNemar test. These analyses remained descriptive "
            "because the subset was not prospectively powered and was frozen "
            "after partial result inspection.",
        ),
    ]
    for heading, text in sections:
        doc.add_heading(heading, level=2)
        add_body(doc, text)

    doc.add_heading("Exact Agent system prompt", level=2)
    add_body(
        doc,
        "The exact system prompt is reproduced below. The user template and "
        "JSON schemas are also supplied as machine-readable files.",
    )
    add_code_block(
        doc,
        (
            MACHINE_DIR / "prompts" / "agent_system_prompt.txt"
        ).read_text(encoding="utf-8"),
    )
    doc.add_heading("Exact direct-LLM system prompt", level=2)
    add_code_block(
        doc,
        (
            MACHINE_DIR / "prompts" / "direct_llm_system_prompt.txt"
        ).read_text(encoding="utf-8"),
    )


def add_notes(doc: Document, data: dict[str, Any]) -> None:
    doc.add_heading("Supplementary Notes", level=1)
    notes = [
        (
            "Supplementary Note 1. Retrieval was not reconstruction",
            "The formal Agent returned 37 claims and every outcome quotation "
            "passed deterministic source verification, but none passed the "
            "reconstruction gate. The null result therefore concerns the "
            "joint availability of unit, basis, conditions and executable "
            "inputs rather than the absence of numbers in the literature.",
        ),
        (
            "Supplementary Note 2. Interpretation of the exploratory Reference",
            "The 20-paper Reference supports descriptive estimates only. The "
            "Agent recovered 18 primary values, the direct LLM recovered 17 "
            "and keyword rules recovered 7. The exact Agent–direct-LLM paired "
            "comparison did not support superiority. The Reference was "
            "single-expert and post-checkpoint.",
        ),
        (
            "Supplementary Note 3. Interpretation of decision disagreement",
            "The Agent answered 13 of 20 decision questions and routed seven "
            "to needs review. Pairwise disagreement among jointly answered "
            "items ranged from 92.3% to 100%. Without independent decision "
            "Gold, this result establishes output instability and selective "
            "coverage, not which answer was scientifically correct.",
        ),
        (
            "Supplementary Note 4. Scope of generalization",
            "The six process families demonstrate operation of one common "
            "evidence contract across heterogeneous studies. They do not "
            "establish universal coverage of industrial solid waste, all "
            "process variables or all document layouts. Complex table "
            "geometry, figure digitization, OCR and supplementary-data "
            "integration remain incomplete.",
        ),
    ]
    for heading, text in notes:
        doc.add_heading(heading, level=2)
        add_body(doc, text)


def add_tables(doc: Document, data: dict[str, Any]) -> None:
    doc.add_heading("Supplementary Tables", level=1)

    doc.add_heading("Supplementary Table S1. Process-family queries", level=2)
    add_table(
        doc,
        ["Process family", "OpenAlex query", "Target"],
        [
            [row["process_family"], row["openalex_query"], 50]
            for row in data["queries"]
        ],
        [2.0, 4.4, 0.4],
    )

    study_flow = read_csv(
        "outputs/paper_results_v1/source_data/table1_study_pipeline.csv"
    )
    doc.add_heading("Supplementary Table S2. Evidence pipeline", level=2)
    add_table(
        doc,
        ["Stage", "Unit", "Count", "Claim role"],
        [
            [row["stage"], row["unit"], row["count"], row["claim_role"]]
            for row in study_flow
        ],
        [2.25, 1.35, 0.65, 2.55],
    )

    status = Counter(row["status"] for row in data["batch"]["papers"])
    doc.add_heading("Supplementary Table S3. Formal Agent disposition", level=2)
    add_table(
        doc,
        ["Status", "Papers", "Interpretation"],
        [
            ["completed", status["completed"], "Schema-valid output; may still fail readiness"],
            ["needs_review", status["needs_review"], "Unresolved evidence or semantic issue"],
            ["abstained", status["abstained"], "No accepted quantitative claim"],
        ],
        [1.35, 0.75, 4.7],
    )

    blocker_counts = Counter(row["blocker"] for row in data["blockers"])
    doc.add_heading("Supplementary Table S4. Reconstruction blockers", level=2)
    add_table(
        doc,
        ["Blocker", "Occurrences"],
        [[key, value] for key, value in blocker_counts.most_common()],
        [5.7, 1.1],
    )

    reference_summary = read_csv(
        "outputs/paper_results_v1/source_data/"
        "table2_exploratory_reference.csv"
    )
    doc.add_heading("Supplementary Table S5. Exploratory Reference summary", level=2)
    add_table(
        doc,
        ["Method", "Correct", "Accuracy", "Unsupported", "Unit match"],
        [
            [
                row["method"],
                row["primary_value_correct"],
                f"{float(row['primary_value_accuracy']):.1%}",
                row["unsafe_answer_count"],
                f"{float(row['unit_accuracy']):.1%}",
            ]
            for row in reference_summary
        ],
        [1.55, 0.8, 1.0, 1.15, 1.1],
    )

    decision_summary = read_csv(
        "outputs/paper_results_v1/source_data/"
        "table3_decision_diagnostics.csv"
    )
    doc.add_heading("Supplementary Table S6. Decision diagnostics", level=2)
    add_table(
        doc,
        ["Method", "Answered", "Needs review", "Coverage", "Quote verified"],
        [
            [
                row["method"],
                row["answered"],
                row["needs_review"],
                f"{float(row['coverage']):.1%}",
                f"{float(row['source_quote_verified_rate_all']):.1%}",
            ]
            for row in decision_summary
        ],
        [1.55, 0.9, 1.1, 1.0, 1.2],
    )

    claim_map = read_csv(
        "outputs/paper_results_v1/source_data/"
        "full_manuscript_claim_evidence_map_v1.csv"
    )
    doc.add_page_break()
    doc.add_heading("Supplementary Table S7. Manuscript claim controls", level=2)
    add_table(
        doc,
        ["ID", "Section", "Status", "Evidence"],
        [
            [
                row["claim_id"],
                row["section"],
                row["status"],
                row["evidence"],
            ]
            for row in claim_map
        ],
        [0.4, 0.8, 1.3, 4.3],
    )

    files = [
        ("verified_fulltexts_101.csv", "101 hash-verified and parsed PDFs"),
        ("formal_agent_inputs_33.csv", "Frozen question–paper inputs"),
        ("quantitative_claims_37.csv", "Item-level claims and readiness"),
        ("claim_blockers_long.csv", "One row per claim blocker"),
        ("claim_conditions_long.csv", "Evidence-linked conditions"),
        ("exploratory_reference_item_results.csv", "20 × 3 method evaluation rows"),
        ("decision_diagnostics_item_results.csv", "20 × 3 decision rows"),
        ("prompts/", "Exact Agent and baseline prompts"),
        ("schemas/", "JSON output schemas"),
        ("configs/", "Frozen study configurations"),
        ("audits/", "Frozen audit summaries"),
    ]
    doc.add_page_break()
    doc.add_heading("Supplementary Table S8. Machine-readable files", level=2)
    add_table(doc, ["File or directory", "Contents"], files, [2.8, 4.0])


def add_machine_data_description(doc: Document) -> None:
    doc.add_heading("Machine-readable Supplementary Data", level=1)
    add_body(
        doc,
        "The accompanying workbook presents human-readable versions of the "
        "main supplementary tables. The supplementary_machine_readable "
        "directory contains flat CSV tables, JSON schemas, exact prompts, "
        "frozen configurations and audit summaries. It excludes source PDFs, "
        "ecoinvent content and other licensed databases. Each release file is "
        "listed with a SHA-256 digest in supplementary_release_manifest.json.",
    )
    add_body(
        doc,
        "The package is designed to reproduce the reported counts and "
        "descriptive metrics, not to redistribute the literature corpus. "
        "Source identifiers and hashes allow a lawful local copy to be "
        "verified against the frozen study input.",
    )


def add_references(doc: Document) -> None:
    doc.add_heading("Supplementary References", level=1)
    refs = [
        "1. Dagdelen, J. et al. Structured information extraction from scientific text with large language models. Nat. Commun. 15, 1418 (2024).",
        "2. Boiko, D. A. et al. Autonomous chemical research with large language models. Nature 624, 570–578 (2023).",
        "3. Szymanski, N. J. et al. An autonomous laboratory for the accelerated synthesis of inorganic materials. Nature 624, 86–91 (2023).",
        "4. Zhao, L. et al. Construction of waste-to-resource knowledge graph for industrial symbiosis identification using large language models. Nat. Commun. 17, 26 (2026).",
        "5. Preuss, N. & You, F. Automating Life Cycle Assessments through Artificial Intelligence Agents and Integrated Assessment Models. Environ. Sci. Technol. 60, 33–48 (2026).",
        "6. Wilkinson, M. D. et al. The FAIR Guiding Principles for scientific data management and stewardship. Sci. Data 3, 160018 (2016).",
    ]
    for ref in refs:
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.line_spacing = 1.0
        run = paragraph.add_run(ref)
        set_run_font(run, size=8.7)


def build_docx(data: dict[str, Any]) -> None:
    doc = Document()
    configure_styles(doc)
    add_title(doc)
    add_contents(doc)
    add_methods(doc, data)
    add_notes(doc, data)
    add_tables(doc, data)
    add_machine_data_description(doc)
    add_references(doc)
    properties = doc.core_properties
    properties.title = TITLE
    properties.subject = "Supplementary methods, tables and reproducibility package"
    properties.author = AUTHOR
    properties.keywords = (
        "solid waste; evidence readiness; supplementary information; "
        "language model; reproducibility"
    )
    doc.save(DOCX_PATH)


def write_summary(data: dict[str, Any]) -> None:
    summary = {
        "generated_at": "2026-07-21",
        "verified_fulltext_count": len(data["verified"]),
        "formal_agent_input_count": len(data["inputs"]),
        "formal_claim_count": len(data["claims"]),
        "verified_outcome_quote_count": sum(
            bool(row["outcome_quote_verified"]) for row in data["claims"]
        ),
        "reconstructible_claim_count": sum(
            bool(row["accepted_for_reconstruction"]) for row in data["claims"]
        ),
        "decision_ready_claim_count": sum(
            bool(row["accepted_for_decision_stress_test"])
            for row in data["claims"]
        ),
        "exploratory_reference_paper_count": data["reference"][
            "selected_reference_count"
        ],
        "exploratory_reference_method_item_count": len(
            data["reference"]["details"]
        ),
        "decision_paper_count": data["decisions"]["paper_count"],
        "decision_method_item_count": len(data["decisions"]["details"]),
        "claim_boundary": (
            "This package supports descriptive reporting of the frozen "
            "execution and post-checkpoint exploratory Reference. It does not "
            "support confirmatory Agent superiority, universal solid-waste "
            "coverage, decision correctness or fully automated LCA."
        ),
    }
    (OUTPUT_DIR / "supplementary_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def write_workbook_payload() -> None:
    sheets = {
        "Study_Flow": "table1_study_pipeline.csv",
        "Verified_Fulltexts": "verified_fulltexts_101.csv",
        "Agent_Inputs": "formal_agent_inputs_33.csv",
        "Claims": "quantitative_claims_37.csv",
        "Blockers": "claim_blockers_long.csv",
        "Conditions": "claim_conditions_long.csv",
        "Agent_Items": "table_s1_formal_agent_items.csv",
        "Reference_Summary": "table2_exploratory_reference.csv",
        "Reference_Items": "exploratory_reference_item_results.csv",
        "Decision_Items": "decision_diagnostics_item_results.csv",
        "Claim_Map": "full_manuscript_claim_evidence_map_v1.csv",
    }
    payload: dict[str, list[list[Any]]] = {}
    for sheet_name, file_name in sheets.items():
        with (MACHINE_DIR / file_name).open(
            encoding="utf-8-sig",
            newline="",
        ) as stream:
            payload[sheet_name] = list(csv.reader(stream))
    (MACHINE_DIR / "supplementary_workbook_payload.json").write_text(
        json.dumps(payload, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def build() -> None:
    data = build_machine_package()
    build_docx(data)
    write_summary(data)
    write_workbook_payload()
    print(DOCX_PATH)
    print(MACHINE_DIR)


if __name__ == "__main__":
    build()
