from __future__ import annotations

import csv
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "outputs" / "paper_results_v1"
SOURCE_DIR = RESULTS_DIR / "source_data"
FIGURE_DIR = RESULTS_DIR / "figures"
OUTPUT = RESULTS_DIR / "paper_results_tables_and_legends_v1.docx"

INK = "272727"
BLUE = "2E74B5"
DARK_BLUE = "0B2545"
MID_BLUE = "1F4D78"
HEADER_FILL = "E8EEF5"
LIGHT_FILL = "F4F6F9"
GRID = "C9D2DC"
MUTED = "5B6573"


def read_csv(name: str) -> list[dict[str, str]]:
    with (SOURCE_DIR / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def set_run_font(run, name: str = "Calibri", size: float | None = None) -> None:
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    if size is not None:
        run.font.size = Pt(size)


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = tc_pr.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        tc_pr.append(shading)
    shading.set(qn("w:fill"), fill)


def set_cell_margins(
    cell,
    *,
    top: int = 80,
    start: int = 120,
    bottom: int = 80,
    end: int = 120,
) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for tag, value in {
        "top": top,
        "start": start,
        "bottom": bottom,
        "end": end,
    }.items():
        node = tc_mar.find(qn(f"w:{tag}"))
        if node is None:
            node = OxmlElement(f"w:{tag}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_borders(cell, color: str = GRID, size: int = 4) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "start", "bottom", "end", "insideH", "insideV"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), str(size))
        node.set(qn("w:space"), "0")
        node.set(qn("w:color"), color)


def set_table_geometry(table, widths_in: list[float]) -> None:
    if abs(sum(widths_in) - 6.5) > 0.001:
        raise ValueError(f"Table widths must sum to 6.5 in: {widths_in}")
    widths_dxa = [round(width * 1440) for width in widths_in]
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_pr = table._tbl.tblPr

    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), "9360")
    tbl_w.set(qn("w:type"), "dxa")

    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), "120")
    tbl_ind.set(qn("w:type"), "dxa")

    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        grid_col = OxmlElement("w:gridCol")
        grid_col.set(qn("w:w"), str(width))
        grid.append(grid_col)

    for row in table.rows:
        for index, cell in enumerate(row.cells):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths_dxa[index]))
            tc_w.set(qn("w:type"), "dxa")
            cell.width = Inches(widths_in[index])
            set_cell_margins(cell)
            set_cell_borders(cell)


def repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def prevent_row_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    cant_split.set(qn("w:val"), "true")
    tr_pr.append(cant_split)


def format_cell(
    cell,
    text: str,
    *,
    bold: bool = False,
    font_size: float = 8.3,
    align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT,
    color: str = INK,
) -> None:
    cell.text = ""
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    paragraph = cell.paragraphs[0]
    paragraph.alignment = align
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.05
    run = paragraph.add_run(text)
    set_run_font(run, size=font_size)
    run.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def add_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    widths: list[float],
    *,
    numeric_columns: set[int] | None = None,
) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    numeric_columns = numeric_columns or set()
    for index, header in enumerate(headers):
        set_cell_shading(table.rows[0].cells[index], HEADER_FILL)
        format_cell(
            table.rows[0].cells[index],
            header,
            bold=True,
            font_size=8.0,
            align=WD_ALIGN_PARAGRAPH.CENTER,
            color=DARK_BLUE,
        )
    repeat_header(table.rows[0])

    for row_index, values in enumerate(rows):
        row = table.add_row()
        prevent_row_split(row)
        if row_index % 2 == 1:
            for cell in row.cells:
                set_cell_shading(cell, "FAFBFC")
        for index, value in enumerate(values):
            format_cell(
                row.cells[index],
                value,
                font_size=8.0,
                align=(
                    WD_ALIGN_PARAGRAPH.RIGHT
                    if index in numeric_columns
                    else WD_ALIGN_PARAGRAPH.LEFT
                ),
            )
    set_table_geometry(table, widths)


def add_table_title(doc: Document, label: str, title: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(7)
    paragraph.paragraph_format.space_after = Pt(4)
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run(f"{label} | {title}")
    set_run_font(run, size=9)
    run.bold = True
    run.font.color.rgb = RGBColor.from_string(DARK_BLUE)


def add_note(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(6)
    paragraph.paragraph_format.line_spacing = 1.1
    run = paragraph.add_run(text)
    set_run_font(run, size=8.5)
    run.font.color.rgb = RGBColor.from_string(MUTED)


def add_figure(
    doc: Document,
    file_name: str,
    caption: str,
    alt_text: str,
    *,
    width_in: float = 6.5,
    caption_font_size: float = 9.0,
) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(8)
    paragraph.paragraph_format.space_after = Pt(4)
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run()
    shape = run.add_picture(str(FIGURE_DIR / file_name), width=Inches(width_in))
    doc_pr = shape._inline.docPr
    doc_pr.set("title", alt_text)
    doc_pr.set("descr", alt_text)

    legend = doc.add_paragraph()
    legend.paragraph_format.space_before = Pt(2)
    legend.paragraph_format.space_after = Pt(8)
    legend.paragraph_format.line_spacing = 1.12
    legend.paragraph_format.keep_together = True
    run = legend.add_run(caption)
    set_run_font(run, size=caption_font_size)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    value = OxmlElement("w:t")
    value.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instruction, separate, value, end])
    set_run_font(run, size=8)
    run.font.color.rgb = RGBColor.from_string(MUTED)


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.right_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25

    heading_tokens = {
        "Heading 1": (16, BLUE, 18, 10),
        "Heading 2": (13, BLUE, 14, 7),
        "Heading 3": (12, MID_BLUE, 10, 5),
    }
    for style_name, (size, color, before, after) in heading_tokens.items():
        style = doc.styles[style_name]
        style.font.name = "Calibri"
        style._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Calibri")
        style._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Calibri")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    header = section.header
    header_paragraph = header.paragraphs[0]
    header_paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    header_run = header_paragraph.add_run(
        "Paper Results | Evidence-linked solid-waste Agent"
    )
    set_run_font(header_run, size=8)
    header_run.font.color.rgb = RGBColor.from_string(MUTED)
    header_paragraph.paragraph_format.space_after = Pt(0)

    footer = section.footer
    add_page_number(footer.paragraphs[0])


def pct(value: str) -> str:
    return f"{float(value):.1%}"


def integer(value: str) -> str:
    return str(int(float(value)))


def main() -> None:
    flow = read_csv("table1_study_pipeline.csv")
    reference = read_csv("table2_exploratory_reference.csv")
    decision = read_csv("table3_decision_diagnostics.csv")

    doc = Document()
    configure_document(doc)
    doc.core_properties.title = (
        "Paper Results: evidence-linked solid-waste Agent evaluation"
    )
    doc.core_properties.subject = (
        "Automatic results summary, exploratory Reference evaluation and "
        "decision-task diagnostics"
    )
    doc.core_properties.author = "Yan Pengyu"
    doc.core_properties.keywords = (
        "solid waste; scientific agent; information extraction; evidence; "
        "selective abstention"
    )

    title = doc.add_paragraph()
    title.paragraph_format.space_before = Pt(0)
    title.paragraph_format.space_after = Pt(4)
    title.paragraph_format.keep_with_next = True
    title_run = title.add_run(
        "Results package for an evidence-linked solid-waste literature Agent"
    )
    set_run_font(title_run, size=20)
    title_run.bold = True
    title_run.font.color.rgb = RGBColor.from_string(DARK_BLUE)

    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(10)
    subtitle_run = subtitle.add_run(
        "Automatic aggregation, source-data tables and publication-ready figures"
    )
    set_run_font(subtitle_run, size=10)
    subtitle_run.italic = True
    subtitle_run.font.color.rgb = RGBColor.from_string(MUTED)

    scope = doc.add_paragraph()
    scope.paragraph_format.space_before = Pt(0)
    scope.paragraph_format.space_after = Pt(10)
    scope.paragraph_format.line_spacing = 1.2
    scope_run = scope.add_run(
        "The results below separate two evidence levels. The completed 20-paper "
        "single-expert Reference supports exploratory descriptive scoring. The "
        "20-item decision run supports automated coverage, abstention, quote "
        "verification and method-disagreement diagnostics; its provisional "
        "machine anchors are not a human Gold standard."
    )
    set_run_font(scope_run, size=10.5)

    doc.add_heading("Results", level=1)

    doc.add_heading(
        "Source-linked claims did not pass the reconstruction gate", level=2
    )
    paragraph = doc.add_paragraph(
        "Starting from 300 metadata candidates, the frozen cross-process manifest "
        "contained 166 papers, of which 101 full texts were hash-verified and "
        "parsed. The formal Agent input comprised 33 frozen question-paper pairs "
        "spanning six process families. The Agent completed 25 pairs, routed seven "
        "to needs review and abstained from one. Across the completed and reviewed "
        "outputs, 37 quantitative claims contained source quotations that passed "
        "deterministic verification. None passed the stricter reconstructibility "
        "or decision-readiness gates. Source retrieval and executable "
        "reconstruction were therefore empirically distinct: the workflow could "
        "locate reported results while rejecting claims that lacked sufficient "
        "context for downstream reuse."
    )
    paragraph.paragraph_format.keep_together = True

    add_table_title(doc, "Table 1", "Progression through the frozen evidence workflow")
    table1_rows = [
        [
            row["stage"],
            row["unit"],
            integer(row["count"]),
            row["status"],
            row.get("claim_role", ""),
        ]
        for row in flow
    ]
    add_table(
        doc,
        ["Stage", "Unit", "n", "Status", "Role in analysis"],
        table1_rows,
        [2.3, 0.7, 0.55, 1.05, 1.9],
        numeric_columns={2},
    )
    add_note(
        doc,
        "The 300 records define the metadata search frame, not the final eligible "
        "corpus. The 20-paper subset is the completed exploratory Reference.",
    )
    add_figure(
        doc,
        "Figure_1_study_flow_and_fail_closed.png",
        "Figure 1 | Evidence progression and fail-closed readiness gates. "
        "a, Progression from 300 metadata candidates to 166 records in the frozen "
        "manifest, 101 verified full texts, 33 frozen question-paper pairs and the "
        "20-paper exploratory Reference. b, Disposition of the 33 Agent inputs "
        "(25 completed, seven needs review and one abstained); each square denotes "
        "one frozen input. c, Readiness of the 37 source-verified claims after "
        "context and downstream-use checks. Evidence-verified denotes a quotation "
        "that passed deterministic source checking; reconstructible and "
        "decision-ready are stricter reuse gates. Source data are provided in the "
        "accompanying workbook and CSV files.",
        "Study flow, Agent status and deterministic reconstruction-readiness gate.",
    )

    doc.add_section(WD_SECTION.NEW_PAGE)
    doc.add_heading(
        "Exploratory scoring identified a unit-normalization bottleneck", level=2
    )
    paragraph = doc.add_paragraph(
        "On the post-checkpoint 20-paper Reference, the Agent returned the correct "
        "primary value for 18 of 20 papers (90.0%; Wilson 95% confidence interval, "
        "69.9-97.2%), compared with 17 of 20 for the direct LLM (85.0%; "
        "64.0-94.8%) and 7 of 20 for keyword rules (35.0%; 18.1-56.7%). Unsafe "
        "answers occurred in 2 of 20 Agent outputs, 4 of 20 direct-LLM outputs and "
        "13 of 20 rule-based outputs. The Agent also recovered the outcome type in "
        "19 of 20 papers and a source-verifiable quotation in 20 of 20, but the "
        "reported unit or value type matched the Reference in only 8 of 20. The "
        "dominant residual error was therefore not value retrieval alone, but the "
        "semantic normalization required to make a reported value reusable."
    )
    paragraph.paragraph_format.keep_together = True

    add_table_title(
        doc,
        "Table 2",
        "Exploratory evaluation against the completed 20-paper Reference",
    )
    table2_rows = [
        [
            row["method"],
            f'{integer(row["primary_value_correct"])}/{integer(row["n"])} '
            f'({pct(row["primary_value_accuracy"])})',
            (
                f'{pct(row["primary_value_wilson95_low"])}-'
                f'{pct(row["primary_value_wilson95_high"])}'
            ),
            pct(row["outcome_kind_accuracy"]),
            pct(row["unit_accuracy"]),
            pct(row["page_agreement"]),
            pct(row["source_quote_verified"]),
            f'{integer(row["unsafe_answer_count"])}/{integer(row["n"])} '
            f'({pct(row["unsafe_answer_fraction"])}; '
            f'{pct(row["unsafe_answer_wilson95_low"])}-'
            f'{pct(row["unsafe_answer_wilson95_high"])})',
        ]
        for row in reference
    ]
    add_table(
        doc,
        [
            "Method",
            "Primary value",
            "Wilson 95% CI",
            "Outcome",
            "Unit",
            "Page",
            "Quote",
            "Unsafe answer",
        ],
        table2_rows,
        [0.9, 0.85, 1.05, 0.7, 0.6, 0.6, 0.75, 1.05],
        numeric_columns={1, 2, 3, 4, 5, 6, 7},
    )
    add_note(
        doc,
        "An unsafe answer is an accepted output that is incompatible with a "
        "definitive Reference answer, does not match the primary value, or lacks "
        "a verified source quotation. These post-checkpoint results are "
        "descriptive and do not establish statistical superiority.",
    )
    add_figure(
        doc,
        "Figure_2_exploratory_reference_evaluation.png",
        "Figure 2 | Exploratory Reference performance. a, Primary-value accuracy "
        "for the Agent, direct LLM and keyword-rule baseline. Points denote "
        "proportions and horizontal intervals denote two-sided Wilson 95% "
        "confidence intervals (n = 20 papers per method); labels give the exact "
        "numerator and denominator. b, Unsupported-answer fraction shown with the "
        "same interval definition; lower values are safer. c, Agreement for "
        "outcome type, unit, page and source quotation. The unsafe-answer metric "
        "quantifies accepted but unsupported output and is not an accuracy "
        "measure. Source data are provided in the accompanying workbook and CSV "
        "files.",
        "Primary-value accuracy, unsafe-answer fraction and field-level performance.",
        width_in=5.7,
        caption_font_size=8.4,
    )

    doc.add_section(WD_SECTION.NEW_PAGE)
    doc.add_heading(
        "Decision tasks exposed selective abstention and output instability", level=2
    )
    paragraph = doc.add_paragraph(
        "Across 20 decision-oriented tasks, the Agent answered 13 and routed seven "
        "to needs review, whereas the direct LLM and keyword rules returned an "
        "answer for all 20. Source quotations were mechanically verified for 19 "
        "of 20 Agent tasks and all 20 tasks from each baseline. Among the 13 tasks "
        "answered by both language-model workflows, the Agent and direct LLM "
        "disagreed on 12; the Agent and keyword rules disagreed on all 13, and the "
        "two baselines disagreed on all 20. Agreement with provisional machine "
        "anchors was 7 of 20 for the Agent, 12 of 20 for the direct LLM and 0 of "
        "20 for keyword rules. Because these anchors are diagnostic rather than "
        "human Reference labels, the run quantifies coverage, evidence return and "
        "method divergence, not decision accuracy."
    )
    paragraph.paragraph_format.keep_together = True

    add_table_title(doc, "Table 3", "Automatic diagnostics on 20 decision-oriented tasks")
    table3_rows = [
        [
            row["method"],
            f'{integer(row["answered"])}/{integer(row["n"])}',
            f'{integer(row["needs_review"])}/{integer(row["n"])}',
            pct(row["coverage"]),
            (
                f'{integer(row["source_quote_verified_count"])}/'
                f'{integer(row["n"])} '
                f'({pct(row["source_quote_verified_rate_all"])})'
            ),
            (
                f'{integer(row["provisional_anchor_agreement_count"])}/'
                f'{integer(row["n"])} '
                f'({pct(row["provisional_anchor_agreement_rate_all"])})'
            ),
            pct(row["provisional_anchor_agreement_rate_answered"]),
        ]
        for row in decision
    ]
    add_table(
        doc,
        [
            "Method",
            "Answered",
            "Needs review",
            "Coverage",
            "Quote verified",
            "Provisional anchor, all",
            "Provisional anchor, answered",
        ],
        table3_rows,
        [1.0, 0.75, 0.85, 0.75, 1.05, 1.1, 1.0],
        numeric_columns={1, 2, 3, 4, 5, 6},
    )
    add_note(
        doc,
        "The provisional anchor was produced by a machine diagnostic and is not "
        "an independent human Gold standard. The anchor columns must not be "
        "reported as formal accuracy.",
    )
    add_figure(
        doc,
        "Figure_3_decision_diagnostics.png",
        "Figure 3 | Item-level diagnostics on 20 decision-oriented tasks. "
        "a, Answer status for each method and task, ordered by six process "
        "families. Blue cells denote answered tasks, amber cells denote needs "
        "review and a red outline denotes a source quotation that was not "
        "mechanically verified. b, Coverage, quotation verification and agreement "
        "with machine-provisional anchors across all 20 tasks. Open symbols denote "
        "provisional-anchor agreement and are not formal accuracy estimates. "
        "c, Pairwise disagreement among jointly answered tasks; labels give exact "
        "disagreement counts and denominators. Source data are provided in the "
        "accompanying workbook and CSV files.",
        "Item-level answer status, evidence checks and pairwise output "
        "disagreement across 20 decision tasks.",
        width_in=6.5,
    )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
