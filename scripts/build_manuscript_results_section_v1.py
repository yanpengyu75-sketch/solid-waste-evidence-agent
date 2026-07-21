from __future__ import annotations

import csv
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "outputs" / "paper_results_v1"
FIGURE_DIR = RESULTS_DIR / "figures"
SOURCE_DIR = RESULTS_DIR / "source_data"
OUTPUT = RESULTS_DIR / "manuscript_results_section_v1.docx"
CLAIM_MAP_OUTPUT = SOURCE_DIR / "results_claim_evidence_map_v1.csv"

FONT = "Times New Roman"
INK = "111111"
MUTED = "666666"


SECTIONS = [
    {
        "heading": (
            "Reported values did not satisfy the reconstruction gate"
        ),
        "paragraphs": [
            (
                "The formal evaluation used a cross-process corpus frozen before "
                "Agent execution. The search produced 300 metadata "
                "candidates, from which 166 records entered the frozen retrieval "
                "manifest and 101 full texts were hash-verified and parsed. "
                "Thirty-three question-paper pairs were then selected as the "
                "formal Agent inputs. They covered battery and electronic-waste "
                "recovery, metal leaching and recovery, polymer and textile "
                "recycling, separation and treatment materials, thermochemical "
                "conversion, and waste-derived cementitious materials (Fig. 1a). "
                "These counts describe successive evidence-processing stages; "
                "the 300 metadata records were a search frame rather than a "
                "formally eligible study population."
            ),
            (
                "The Agent completed 25 of the 33 frozen inputs, routed seven to "
                "needs review, and abstained from one (Fig. 1b). Its outputs "
                "contained 37 quantitative claims: 30 scalar values, six ranges, "
                "and one set of replicate values. All 37 claims retained a source "
                "quotation that passed deterministic text verification. However, "
                "none satisfied the stricter reconstruction gate, and no claim "
                "was admitted to the decision-ready set (Fig. 1c). The gate "
                "required more than the presence of a number in a verified "
                "sentence: the reported value also had to retain a usable value "
                "type, unit, reference basis, and sufficient experimental or "
                "process context for reuse outside the source passage. The "
                "formal null result therefore distinguished source-grounded "
                "retrieval from executable data reconstruction."
            ),
        ],
        "figure": "Figure_1_study_flow_and_fail_closed.png",
        "figure_width": 5.5,
        "caption": (
            "Figure 1 | Evidence progression and fail-closed readiness gates. "
            "a, Progression from 300 metadata candidates to 166 records in the "
            "frozen manifest, 101 verified full texts, 33 frozen question-paper "
            "pairs and the 20-paper exploratory Reference. b, Disposition of the "
            "33 Agent inputs (25 completed, seven needs review and one "
            "abstained); each square denotes one frozen input. c, Readiness of "
            "the 37 source-verified claims after context and downstream-use "
            "checks. Evidence-verified denotes a quotation that passed "
            "deterministic source checking; reconstructible and decision-ready "
            "are stricter reuse gates."
        ),
        "alt": (
            "Three-panel figure showing corpus progression, status of 33 formal "
            "Agent inputs, and the reduction from 37 evidence-verified claims to "
            "zero reconstructible or decision-ready claims."
        ),
    },
    {
        "heading": (
            "Unit semantics limited downstream reuse despite high value retrieval"
        ),
        "paragraphs": [
            (
                "A post-checkpoint subset of 20 question-paper pairs was checked "
                "against a completed single-expert Reference. The Agent returned "
                "the correct primary value for 18 of 20 papers (90.0%; Wilson 95% "
                "confidence interval, 69.9-97.2%), compared with 17 of 20 for the "
                "direct LLM (85.0%; 64.0-94.8%) and 7 of 20 for keyword rules "
                "(35.0%; 18.1-56.7%) (Fig. 2a). The Agent-direct LLM difference "
                "comprised one paper, and the paired discordance did not support "
                "a superiority claim (two-sided exact McNemar p = 1.0). The "
                "comparison with keyword rules was larger, but the subset was "
                "not designed as a prospectively powered confirmatory "
                "experiment."
            ),
            (
                "Accepted but unsupported answers occurred in 2 of 20 Agent "
                "outputs, 4 of 20 direct-LLM outputs, and 13 of 20 keyword-rule "
                "outputs (Fig. 2b). The corresponding Wilson intervals were "
                "2.8-30.1%, 8.1-41.6%, and 43.3-81.9%, respectively. Field-level "
                "results showed that primary-value retrieval and semantic "
                "normalization were not equivalent tasks (Fig. 2c). The Agent "
                "matched the outcome type in 95% of papers, the page in 80%, and "
                "a source-verifiable quotation in 100%, but matched the reported "
                "unit or value type in only 40%. The direct LLM reached 100%, "
                "60%, 95%, and 15% on the same fields, whereas keyword rules "
                "reached 90%, 45%, 100%, and 50%. Keyword matching could "
                "therefore return a verifiable sentence without reliably "
                "identifying the requested value. Conversely, the Agent's higher "
                "value accuracy did not resolve the unit and reference-basis "
                "information required for downstream modelling."
            ),
        ],
        "figure": "Figure_2_exploratory_reference_evaluation.png",
        "figure_width": 6.2,
        "caption": (
            "Figure 2 | Exploratory Reference performance. a, Primary-value "
            "accuracy for the Agent, direct LLM and keyword-rule baseline. "
            "Points denote proportions and horizontal intervals denote "
            "two-sided Wilson 95% confidence intervals (n = 20 papers per "
            "method); labels give the exact numerator and denominator. b, "
            "Unsupported-answer fraction shown with the same interval "
            "definition; lower values are safer. c, Agreement for outcome type, "
            "unit, page and source quotation. The unsupported-answer metric "
            "quantifies accepted but unsupported output and is not an accuracy "
            "measure."
        ),
        "alt": (
            "Three-panel statistical figure comparing primary-value accuracy, "
            "unsupported-answer fraction, and field-level agreement for the "
            "Agent, direct LLM, and keyword rules on 20 papers."
        ),
    },
    {
        "heading": (
            "Decision outputs diverged across methods under selective abstention"
        ),
        "paragraphs": [
            (
                "We next applied the three methods to 20 decision-oriented "
                "questions distributed across the same six process families. "
                "The set contained 11 top-choice questions, four optimum "
                "questions, two ranking questions, two curve-extremum questions, "
                "and one hotspot question. The Agent answered 13 tasks and "
                "routed seven to needs review, giving 65% answer coverage. The "
                "direct LLM and keyword rules answered all 20 tasks (Fig. 3a,b). "
                "Source quotations were mechanically verified for 19 of 20 "
                "Agent tasks and for all baseline tasks. Thus, the Agent's lower "
                "coverage reflected selective refusal rather than a failure to "
                "return any source-linked text."
            ),
            (
                "The methods frequently produced different decisions from the "
                "same papers. Among the 13 tasks jointly answered by the Agent "
                "and direct LLM, their outputs disagreed on 12 (92.3%). The Agent "
                "and keyword rules disagreed on all 13 jointly answered tasks, "
                "and the two always-answer baselines disagreed on all 20 "
                "(Fig. 3c). Agreement with machine-provisional anchors was 7 of "
                "20 for the Agent, 12 of 20 for the direct LLM, and 0 of 20 for "
                "keyword rules. These anchors were generated for automatic "
                "diagnosis and were not an independent human Gold standard. "
                "Consequently, this experiment measured coverage, evidence "
                "return, abstention, and output divergence; it did not establish "
                "which method made the correct engineering decision."
            ),
            (
                "The current experiments support a narrower conclusion. The "
                "workflow recovered source-linked numerical "
                "results across heterogeneous solid-waste process families and "
                "made missing contextual information visible through needs-review "
                "and abstention states. It did not yet convert the extracted "
                "claims into reusable life-cycle inventories or validate "
                "automated route selection. The main empirical bottleneck was "
                "therefore not locating reported numbers, but retaining the "
                "units, bases, conditioning variables, and comparison structure "
                "needed to use those numbers in an executable model."
            ),
        ],
        "figure": "Figure_3_decision_diagnostics.png",
        "figure_width": 6.45,
        "caption": (
            "Figure 3 | Item-level diagnostics on 20 decision-oriented tasks. "
            "a, Answer status for each method and task, ordered by six process "
            "families. Blue cells denote answered tasks, amber cells denote "
            "needs review and a red outline denotes a source quotation that was "
            "not mechanically verified. b, Coverage, quotation verification and "
            "agreement with machine-provisional anchors across all 20 tasks. "
            "Open symbols denote provisional-anchor agreement and are not formal "
            "accuracy estimates. c, Pairwise disagreement among jointly answered "
            "tasks; labels give exact disagreement counts and denominators."
        ),
        "alt": (
            "Three-panel diagnostic figure showing task-level answer status "
            "across six process families, method coverage and quotation checks, "
            "and pairwise output disagreement."
        ),
    },
]


CLAIM_MAP = [
    {
        "claim_id": "R1",
        "claim": (
            "The formal run used 33 frozen question-paper pairs selected from "
            "101 verified full texts across six process families."
        ),
        "evidence": (
            "outputs/paper_results_v1/source_data/table1_study_pipeline.csv; "
            "outputs/paper_results_v1/source_data/table_s1_formal_agent_items.csv"
        ),
        "figure_panel": "Figure 1a",
        "status": "descriptive_supported",
        "prohibited_extension": (
            "Do not call the 300 metadata candidates formally included papers."
        ),
    },
    {
        "claim_id": "R2",
        "claim": (
            "The Agent completed 25 inputs, routed seven to needs review, and "
            "abstained from one."
        ),
        "evidence": (
            "outputs/paper_results_v1/source_data/"
            "table_s1_status_distribution.csv"
        ),
        "figure_panel": "Figure 1b",
        "status": "descriptive_supported",
        "prohibited_extension": (
            "Completion status is not extraction accuracy or downstream utility."
        ),
    },
    {
        "claim_id": "R3",
        "claim": (
            "All 37 extracted claims had mechanically verified source evidence, "
            "but none passed the reconstructibility or decision-readiness gates."
        ),
        "evidence": (
            "outputs/paper_results_v1/source_data/table1_study_pipeline.csv; "
            "results/evidence_readiness_v3/reconstruction_audit.json"
        ),
        "figure_panel": "Figure 1c",
        "status": "formal_null_result",
        "prohibited_extension": (
            "Do not describe these claims as model-ready LCI data."
        ),
    },
    {
        "claim_id": "R4",
        "claim": (
            "On the 20-paper exploratory Reference, primary-value accuracy was "
            "18/20 for the Agent, 17/20 for the direct LLM, and 7/20 for rules."
        ),
        "evidence": (
            "outputs/paper_results_v1/source_data/"
            "table2_exploratory_reference.csv; "
            "results/evidence_readiness_v3/exploratory_reference_statistics.json"
        ),
        "figure_panel": "Figure 2a",
        "status": "exploratory_descriptive",
        "prohibited_extension": (
            "Do not claim Agent superiority over the direct LLM."
        ),
    },
    {
        "claim_id": "R5",
        "claim": (
            "Unsupported answers occurred in 2/20 Agent outputs, 4/20 direct-LLM "
            "outputs, and 13/20 rule outputs."
        ),
        "evidence": (
            "outputs/paper_results_v1/source_data/"
            "table2_exploratory_reference.csv"
        ),
        "figure_panel": "Figure 2b",
        "status": "exploratory_descriptive",
        "prohibited_extension": (
            "Do not infer population-level safety from this fixed subset."
        ),
    },
    {
        "claim_id": "R6",
        "claim": (
            "Unit or value-type agreement remained low even when primary values "
            "and quotations were often recovered."
        ),
        "evidence": (
            "outputs/paper_results_v1/source_data/table2_secondary_metrics.csv"
        ),
        "figure_panel": "Figure 2c",
        "status": "exploratory_descriptive",
        "prohibited_extension": (
            "Do not describe unit normalization as solved."
        ),
    },
    {
        "claim_id": "R7",
        "claim": (
            "The Agent answered 13/20 decision tasks and routed 7/20 to needs "
            "review, while both baselines answered all tasks."
        ),
        "evidence": (
            "outputs/paper_results_v1/source_data/"
            "table3_decision_diagnostics.csv; "
            "outputs/paper_results_v1/source_data/"
            "table_s1_decision_item_matrix.csv"
        ),
        "figure_panel": "Figure 3a-b",
        "status": "automatic_diagnostic",
        "prohibited_extension": (
            "Coverage and abstention do not establish decision accuracy."
        ),
    },
    {
        "claim_id": "R8",
        "claim": (
            "Pairwise disagreement ranged from 92.3% to 100% among jointly "
            "answered decision tasks."
        ),
        "evidence": (
            "outputs/paper_results_v1/source_data/"
            "table3_pairwise_disagreement.csv"
        ),
        "figure_panel": "Figure 3c",
        "status": "automatic_diagnostic",
        "prohibited_extension": (
            "Machine-provisional anchors are not Gold labels."
        ),
    },
]


def set_run_font(run, *, size: float, bold: bool = False, italic: bool = False) -> None:
    run.font.name = FONT
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), FONT)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), FONT)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor.from_string(INK)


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
    set_run_font(run, size=9)
    run.font.color.rgb = RGBColor.from_string(MUTED)


def configure_styles(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Inches(0.85)
    section.bottom_margin = Inches(0.85)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)
    section.header_distance = Inches(0.49)
    section.footer_distance = Inches(0.49)

    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal._element.rPr.rFonts.set(qn("w:ascii"), FONT)
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
    normal.font.size = Pt(11)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25

    h1 = doc.styles["Heading 1"]
    h1.font.name = FONT
    h1._element.rPr.rFonts.set(qn("w:ascii"), FONT)
    h1._element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
    h1.font.size = Pt(15)
    h1.font.bold = True
    h1.font.color.rgb = RGBColor.from_string(INK)
    h1.paragraph_format.space_before = Pt(14)
    h1.paragraph_format.space_after = Pt(6)
    h1.paragraph_format.keep_with_next = True

    h2 = doc.styles["Heading 2"]
    h2.font.name = FONT
    h2._element.rPr.rFonts.set(qn("w:ascii"), FONT)
    h2._element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
    h2.font.size = Pt(12)
    h2.font.bold = True
    h2.font.color.rgb = RGBColor.from_string(INK)
    h2.paragraph_format.space_before = Pt(12)
    h2.paragraph_format.space_after = Pt(4)
    h2.paragraph_format.keep_with_next = True

    footer = section.footer.paragraphs[0]
    add_page_number(footer)


def add_title(doc: Document) -> None:
    title = doc.add_paragraph()
    title.paragraph_format.space_before = Pt(0)
    title.paragraph_format.space_after = Pt(4)
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = title.add_run("Results")
    set_run_font(run, size=16, bold=True)

    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_before = Pt(0)
    subtitle.paragraph_format.space_after = Pt(10)
    subtitle.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = subtitle.add_run(
        "Numerical evidence extraction across heterogeneous solid-waste studies"
    )
    set_run_font(run, size=10.5, italic=True)
    run.font.color.rgb = RGBColor.from_string(MUTED)


def add_body_paragraph(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph(text)
    paragraph.paragraph_format.keep_together = False
    paragraph.paragraph_format.widow_control = True


def add_figure(
    doc: Document,
    file_name: str,
    caption: str,
    alt: str,
    *,
    width: float,
) -> None:
    image_paragraph = doc.add_paragraph()
    image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    image_paragraph.paragraph_format.space_before = Pt(8)
    image_paragraph.paragraph_format.space_after = Pt(3)
    image_paragraph.paragraph_format.keep_with_next = True
    run = image_paragraph.add_run()
    shape = run.add_picture(str(FIGURE_DIR / file_name), width=Inches(width))
    shape._inline.docPr.set("title", alt)
    shape._inline.docPr.set("descr", alt)

    legend = doc.add_paragraph()
    legend.paragraph_format.space_before = Pt(0)
    legend.paragraph_format.space_after = Pt(9)
    legend.paragraph_format.line_spacing = 1.08
    legend.paragraph_format.keep_together = True
    run = legend.add_run(caption)
    set_run_font(run, size=9)


def write_claim_map() -> None:
    CLAIM_MAP_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with CLAIM_MAP_OUTPUT.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(CLAIM_MAP[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(CLAIM_MAP)


def build() -> None:
    doc = Document()
    configure_styles(doc)
    add_title(doc)

    for section in SECTIONS:
        doc.add_heading(section["heading"], level=2)
        for paragraph in section["paragraphs"]:
            add_body_paragraph(doc, paragraph)
        add_figure(
            doc,
            section["figure"],
            section["caption"],
            section["alt"],
            width=section["figure_width"],
        )

    properties = doc.core_properties
    properties.title = (
        "Results: evidence-linked extraction and fail-closed decision diagnostics"
    )
    properties.subject = "Solid-waste literature Agent manuscript Results section"
    properties.author = ""
    properties.keywords = (
        "solid waste; literature extraction; evidence verification; "
        "abstention; decision diagnostics"
    )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    write_claim_map()


if __name__ == "__main__":
    build()
