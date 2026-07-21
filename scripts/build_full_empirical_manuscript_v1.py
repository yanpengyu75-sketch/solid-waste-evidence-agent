from __future__ import annotations

import csv
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from build_manuscript_results_section_v1 import (
    FIGURE_DIR,
    SECTIONS as RESULTS_SECTIONS,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "paper_results_v1"
OUTPUT = OUTPUT_DIR / "full_empirical_manuscript_v1.docx"
CLAIM_MAP_OUTPUT = (
    OUTPUT_DIR / "source_data" / "full_manuscript_claim_evidence_map_v1.csv"
)

FONT = "Times New Roman"
INK = "111111"
MUTED = "666666"


TITLE = (
    "An auditable language-model benchmark reveals a gap between reported "
    "results and computational reuse in solid-waste valorization"
)
AUTHOR = "Pengyu Yan"
AFFILIATION = "Heilongjiang University of Science and Technology"
EMAIL = "yanpengyu75@gmail.com"
REPOSITORY_URL = (
    "https://github.com/yanpengyu75-sketch/solid-waste-evidence-agent"
)

ABSTRACT = (
    "Life-cycle and process models for solid-waste valorization depend on "
    "foreground evidence that is often distributed across experimental "
    "descriptions, tables, figures and supplementary files. A reported number "
    "is not necessarily a reusable model input: its unit, reference basis, "
    "conditions, comparator and provenance must remain identifiable. We "
    "evaluated an auditable language-model workflow designed to distinguish "
    "source-linked numerical retrieval from evidence sufficient for "
    "computational reconstruction. A cross-process search frame contained 300 "
    "metadata candidates. After a frozen retrieval sequence, 101 full texts "
    "were byte-verified and parsed, and 33 question–paper pairs spanning six "
    "solid-waste valorization families entered the Agent run. The Agent "
    "returned 37 quantitative claims, all with quotations that passed "
    "deterministic source-text verification; none passed the stricter "
    "reconstruction gate. On a post-checkpoint exploratory fixed subset of 20 "
    "papers, primary-value agreement was 18/20 for the Agent, 17/20 for a "
    "direct language-model baseline and 7/20 for keyword rules. The paired "
    "Agent–direct-model difference did not support a superiority claim. In a "
    "separate set of 20 decision-oriented questions, the Agent answered 13 "
    "and routed 7 to needs review, whereas both always-answer baselines "
    "returned an answer for all 20; machine-provisional anchor agreement was "
    "not treated as a correctness label. The results show that quotation "
    "recovery and numerical answer retrieval can coexist with zero "
    "computationally reusable claims under a conservative evidence gate. The "
    "useful role of the workflow is therefore not autonomous life-cycle "
    "assessment, but auditable evidence triage that exposes missing semantics "
    "and prevents unsupported reuse."
)

KEYWORDS = (
    "solid-waste valorization; literature mining; quantitative evidence; "
    "life-cycle inventory; abstention; reproducible research"
)


INTRODUCTION = [
    (
        "Environmental assessment is often the point at which a waste-"
        "valorization proposal is compared with disposal, primary-material "
        "production or an alternative recovery route. The comparison is "
        "particularly consequential for emerging technologies because drying, "
        "reagent production, electricity demand, transport, yield losses and "
        "secondary-residue treatment can offset a benefit that is apparent at "
        "the level of waste consumption alone. Life-cycle assessment (LCA) "
        "provides a structured basis for identifying such burden shifting, but "
        "its usefulness depends on the quality and comparability of the "
        "foreground inventory. Recent work on waste LCA has emphasized that "
        "future assessments must address changing technologies, system "
        "boundaries and data availability rather than treat the waste stream "
        "as a sufficient description of the product system [1–3]."
    ),
    (
        "The practical difficulty is not simply that relevant numbers are hard "
        "to find. A value reported as a yield, recovery, capacity, strength or "
        "environmental indicator is interpretable only in relation to its unit, "
        "denominator, wet or dry basis, operating conditions, material identity "
        "and comparison frame. These details are commonly split between the "
        "abstract, results text, tables, figure captions and supplementary "
        "files. The same nominal waste name can refer to materials with "
        "different composition and pre-treatment, while the same outcome name "
        "can refer to different bases or test conditions. Consequently, the "
        "presence of a numerical sentence is a weak test of whether a result "
        "can be transferred into an LCI, process model or engineering "
        "comparison."
    ),
    (
        "Language models and agentic workflows offer a practical response to "
        "the scale of this problem. Scientific-information extraction systems "
        "have shown that large language models can convert technical prose "
        "into structured entities and relations [6]. Recent work has applied "
        "language-model mining to material-substitution studies and "
        "waste-to-resource knowledge graphs [7,8], while LCA-focused studies "
        "have explored text-based inventory collection, database matching and "
        "broader automation of LCA tasks [4,5,9]. Autonomous-science systems "
        "such as Coscientist and A-Lab demonstrate a related principle: the "
        "value of an agent is established by the quality of an externally "
        "checkable downstream outcome, not by the number of tools exposed in "
        "the interface [10,11]. The 2026 review of AI agents and integrated "
        "assessment models reaches a similar conclusion for automated LCA: "
        "automation is promising, but rigorous evidence about output quality "
        "and trustworthy use remains limited [4]."
    ),
    (
        "A remaining methodological gap lies between source-grounded retrieval "
        "and computational reuse. Existing extraction evaluations often score "
        "whether a target field or relation was recovered. For environmental "
        "modelling, however, a safe acceptance decision must also account for "
        "whether the source supports the unit or quantitative type, the "
        "reference basis, the conditions needed to interpret the value, and "
        "the comparator or boundary required for a decision claim. These "
        "requirements are especially important because plausible but "
        "unsupported language-model outputs have already been identified as a "
        "risk in environmental research [12]. They cannot be replaced by a "
        "universal ontology for every "
        "solid-waste process. They can instead be expressed as a common "
        "evidence contract around a quantitative or comparative claim, while "
        "process-specific variables remain evidence-linked conditions. This "
        "formulation also permits the workflow to abstain when a paper contains "
        "a number but not enough information to use it safely."
    ),
    (
        "Here we evaluate such a workflow across six solid-waste valorization "
        "families: battery and electronic-waste recovery, metal leaching and "
        "recovery, polymer and textile recycling, separation and treatment "
        "materials, thermochemical conversion, and waste-derived cementitious "
        "materials. The study has three linked aims. First, it measures how "
        "often an evidence-linked quantitative claim reaches a deterministic "
        "reconstruction state after source verification. Second, it compares "
        "selective Agent outputs with a direct language-model answer and a "
        "keyword-based retrieval rule. Third, it records how coverage, "
        "abstention and output divergence behave on decision-oriented questions "
        "without treating machine-generated anchors as independent truth. The "
        "result is deliberately narrower than an automated LCA claim: it is an "
        "empirical assessment of whether reported numerical results retain the "
        "information needed for computational reuse."
    ),
]


METHODS_SECTIONS = [
    (
        "Study design and estimand",
        [
            (
                "The study was designed as environmental meta-research using an "
                "auditable language-model workflow as a measurement instrument. "
                "The unit of analysis was a paper–claim pair: one scientific "
                "question linked to one quantitative or comparative result in "
                "one source article. The common object was intentionally not a "
                "closed list of process-specific fields. It was a reported "
                "outcome together with the material or feedstock, valorization "
                "route and evidence needed to interpret that outcome."
            ),
            (
                "The primary estimand was the distribution of evidence "
                "readiness states among frozen Agent outputs. A claim was "
                "classified as not quantitatively assessable when no "
                "evidence-verified outcome was available; reported but not "
                "reconstructible when an outcome was reported but its unit, "
                "basis, conditions or required reconstruction inputs were "
                "incomplete; reconstructible when the reported outcome and "
                "required inputs were evidence-linked and complete; and "
                "decision-stress-test ready when, in addition, a comparative "
                "claim had a verified comparator, a reported or explicitly "
                "inapplicable boundary, and at least one declared stressor. "
                "The final readiness state was assigned by deterministic code, "
                "not by the language model."
            ),
        ],
    ),
    (
        "Corpus discovery and frozen full-text retrieval",
        [
            (
                "Metadata discovery used the OpenAlex Works API [14] with a "
                "publication window from 1 January 2020 through 16 July 2026. "
                "Six process-family queries were used, with a target of 50 "
                "DOI-bearing journal articles per family: waste-derived "
                "cementitious materials, thermochemical conversion, metal "
                "leaching and recovery, battery or electronic-waste recovery, "
                "polymer or textile recycling, and separation or treatment "
                "materials. This produced 300 metadata candidates. The pool was "
                "a search frame only; it was not treated as a formally eligible "
                "study population or a Gold set. Title-level exclusion and "
                "needs-review rules removed obvious reviews and flagged papers "
                "with titles centred on prediction, LCA or techno-economic "
                "analysis, but no title rule was used as a final full-text "
                "inclusion decision."
            ),
            (
                "The formal retrieval queue was frozen before download "
                "outcomes were observed. Historical development papers, the "
                "retrieval-pilot queue, title-level needs-review records and "
                "records marked closed in the metadata source were excluded from "
                "the formal queue. The first queue contained 166 records and a "
                "reserve sequence contained 94 records. The reserve sequence "
                "could be used only in its pre-frozen order if the target number "
                "of verified full texts was not reached. In total, 189 records "
                "were attempted, 101 PDFs passed byte-level and SHA-256 checks, "
                "and all 101 were successfully parsed. Retrieval status was "
                "kept separate from article eligibility, paywall status and "
                "Agent performance."
            ),
        ],
    ),
    (
        "Question construction and semantic uniqueness",
        [
            (
                "A question-construction pass was run before the tested Agent "
                "execution. For each verified article, the same model identifier "
                "used in the Agent run (gpt-5.6-terra; low reasoning effort; "
                "temperature 0; one retry; four parallel workers) was asked to "
                "select at most one author-reported scalar or numeric range. "
                "The question had to identify the material or product, "
                "valorization route and outcome metric without revealing the "
                "numeric answer. A contiguous quotation had to contain the "
                "outcome value, compact unit or quantitative type, metric basis "
                "and two to four semantic keywords."
            ),
            (
                "The resulting packet was checked deterministically. The quote "
                "had to be found in the source PDF, every keyword had to occur "
                "in both the question and the quote, and the same semantic "
                "signature had to identify a unique numeric candidate in the "
                "article. Reviews, papers without a suitable single-sentence "
                "result, and papers with multiple or mismatched candidates "
                "were not forced into the tested input set. Thirty-three of "
                "101 verified full texts passed this precheck, with at least "
                "one item from each of the six process families. The numerical "
                "anchor stored in each packet was marked "
                "machine_provisional_not_gold."
            ),
        ],
    ),
    (
        "Document ingestion and source-evidence verification",
        [
            (
                "PDF text was extracted page by page with PyMuPDF. Each source "
                "file was identified by its SHA-256 digest, and page text was "
                "retained with explicit page markers. When an article exceeded "
                "the runtime character limit, pages were selected by a "
                "deterministic relevance score based on the scientific "
                "question and terms such as results, yield, recovery, "
                "efficiency, optimum, table and figure. The selected source "
                "pages, source hash and model configuration were retained in "
                "the run audit."
            ),
            (
                "A quotation was considered source-verified only when the "
                "normalized quotation was found in the declared page, or when "
                "the same quotation occurred on exactly one other page and "
                "could be deterministically relocated. Normalization applied "
                "Unicode compatibility normalization, removal of soft "
                "hyphens and zero-width characters, dehyphenation across line "
                "breaks and whitespace folding. This check established that a "
                "string occurred in the PDF; it did not establish that the "
                "string supplied sufficient semantic support for a modelling "
                "claim."
            ),
        ],
    ),
    (
        "Evidence-constrained Agent",
        [
            (
                "The Agent received the verified article text selected by the "
                "frozen page selector, the frozen scientific question and a "
                "maximum claim count. It did not receive the question packet, "
                "the machine-provisional answer, the human Reference, the "
                "baseline outputs or any Gold path. The output schema recorded "
                "the claim text, material or waste stream, valorization route, "
                "outcome kind, values or range, curve points, ranking or "
                "optimum structure, unit or quantitative type, reference basis, "
                "conditions, comparator, reconstruction reference, boundary "
                "status, uncertainty status, available stressors and unresolved "
                "conflicts. Every accepted component carried a page, locator "
                "and quotation."
            ),
            (
                "The language model was restricted to semantic extraction and "
                "evidence reporting. It could represent a scalar, range, "
                "replicate set, curve, ranking or optimum without converting "
                "these structures into a scalar. Missing or incompatible "
                "information was represented as not reported or needs review. "
                "The deterministic layer then verified each evidence anchor and "
                "applied the readiness contract. A failed semantic repair did "
                "not alter a numerical value, and no claim was promoted to a "
                "higher readiness state merely because the model returned a "
                "number."
            ),
        ],
    ),
    (
        "Readiness classification",
        [
            (
                "The reconstruction gate required evidence-verified claim text "
                "and outcome, verified material and route, a non-empty unit or "
                "quantitative type, a reference basis, reported conditions or "
                "an explicit not-applicable status, a reconstruction reference, "
                "complete required inputs and no unresolved source conflict. "
                "For comparative claims, the decision gate additionally "
                "required a verified comparator, a reported or not-applicable "
                "boundary and at least one pre-declared stressor. The gate "
                "therefore tested whether a claim could be used outside the "
                "sentence in which it appeared, rather than whether a number "
                "could be copied from that sentence."
            ),
            (
                "Ranges and replicate values were retained as structured "
                "objects. They were not reduced to a midpoint or mean for the "
                "purpose of passing the gate. The gate also retained a "
                "distinction between a reported value and an executable "
                "reconstruction: a source quotation could be verified while "
                "the associated unit, basis, conditions or model inputs "
                "remained insufficient."
            ),
        ],
    ),
    (
        "Baselines and exploratory human Reference",
        [
            (
                "Two automated baselines received the same source article and "
                "scientific question but remained isolated from the Agent "
                "outputs and provisional anchors. The direct-LLM baseline used "
                "the same model and query-conditioned page selector without "
                "the full claim schema, evidence gate or readiness gate. The "
                "keyword baseline used deterministic question-token matching "
                "and numeric-sentence retrieval without an LLM or "
                "process-specific schema. Quote verification was performed "
                "after generation for all three methods."
            ),
            (
                "A single-expert blinded Reference was prepared for 20 of the "
                "33 frozen question–paper pairs. The subset was fixed after "
                "the first ten completed rows had already been inspected, so "
                "it was treated as a post-checkpoint exploratory fixed subset, "
                "not a prospectively powered confirmatory sample. The expert "
                "did not see Agent outputs, baseline outputs or "
                "machine-provisional anchors. The worksheet recorded "
                "answerability, outcome kind, values, unit or type, basis, "
                "page and quotation, condition completeness, reconstruction "
                "state, comparator and boundary status. Because the Reference "
                "was single-expert, no inter-annotator agreement or "
                "adjudication statistic was calculated."
            ),
        ],
    ),
    (
        "Decision-oriented diagnostics and statistics",
        [
            (
                "A separate fixed set of 20 questions tested outcomes that "
                "could affect an engineering or environmental comparison: "
                "11 top-choice questions, four optimum questions, two ranking "
                "questions, two curve-extremum questions and one hotspot "
                "question. The set covered the same six process families. "
                "For each method we recorded answer coverage, needs-review "
                "rate, quotation verification and pairwise disagreement among "
                "jointly answered items. Agreement with the machine-provisional "
                "anchor was retained only as a diagnostic label; it was not "
                "used as a correctness score."
            ),
            (
                "Primary-value accuracy and unsupported-answer proportions in "
                "the 20-paper exploratory subset were summarized with two-sided "
                "Wilson 95% confidence intervals. Paired Agent–baseline "
                "correctness was examined with an exact two-sided McNemar test. "
                "These intervals and tests were descriptive because the subset "
                "was selected after partial result inspection and was not "
                "frozen as a powered superiority experiment. Formal decision "
                "accuracy, model superiority, human-efficiency effects and "
                "downstream LCA performance were not estimable from the "
                "executed design."
            ),
        ],
    ),
    (
        "Reproducibility and claim controls",
        [
            (
                "The retrieval manifest, source hashes, question packets, "
                "Agent and baseline inputs, outputs, readiness results and "
                "figure source data were versioned separately. Gold and "
                "Reference files were kept outside the Agent runtime input "
                "tree. The Agent execution was frozen at commit 7854f9316d71; "
                "the full hash remains in the versioned configuration. The "
                "results and claim map were generated from the corresponding "
                "audit artifacts. Source PDFs are not redistributed when "
                "licensing does not permit it; the hash manifest and "
                "deterministic verification scripts permit re-identification "
                "from a lawful copy."
            ),
            (
                "The analysis was intentionally fail-closed. A paper could "
                "contribute to the corpus, a question could pass semantic "
                "uniqueness, and a quotation could be verified without the "
                "result becoming reconstructible. This separation prevents "
                "retrieval success, source-string agreement or model "
                "confidence from being presented as evidence of downstream "
                "engineering validity."
            ),
        ],
    ),
]


DISCUSSION_SECTIONS = [
    (
        "The reported number was not the reusable object",
        [
            (
                "The central finding is a separation between retrieval and "
                "reuse. Across 33 frozen question–paper pairs, the Agent "
                "returned 37 quantitative claims and every retained quotation "
                "was found in the source PDF by deterministic text "
                "verification. Nevertheless, none passed the reconstruction "
                "gate. This was not a technical execution failure: the gate "
                "ran to completion and rejected claims because the information "
                "needed to interpret or reproduce them was not jointly "
                "available in the extracted record. The null result therefore "
                "concerns evidence sufficiency, not the existence of numerical "
                "results in the literature."
            ),
            (
                "The exploratory Reference makes the same distinction at the "
                "answer level. The Agent recovered the primary value on 18 of "
                "20 fixed papers, yet unit or value-type agreement was only "
                "40% and the complete reconstruction reference contained "
                "seven definitive cases on which the readiness gate accepted "
                "none. A system can therefore be useful for locating a result "
                "while still being unsafe as a data compiler. This is the "
                "relevant distinction for LCI work, where a numerically precise "
                "exchange with an ambiguous basis can be more misleading than "
                "an explicit missing value."
            ),
        ],
    ),
    (
        "What the Agent adds over answer retrieval",
        [
            (
                "The Agent's contribution is best understood as selective "
                "evidence handling rather than autonomous assessment. On the "
                "20-paper exploratory subset, the Agent and direct language "
                "model had similar primary-value performance (18/20 versus "
                "17/20), and their paired difference was not statistically "
                "informative. The more consequential difference was procedural: "
                "the Agent preserved structured evidence fields and could "
                "lower readiness or route a case to needs review instead of "
                "forcing a completed answer. Unsupported answers occurred in "
                "2/20 Agent outputs, compared with 4/20 for the direct model "
                "and 13/20 for keyword rules. These values are descriptive "
                "and cannot establish population-level safety, but they show "
                "why answer accuracy alone is not a sufficient endpoint."
            ),
            (
                "The decision diagnostics reinforce this interpretation. The "
                "Agent answered 13 of 20 tasks and routed seven to needs "
                "review, while both baselines answered all 20. Among jointly "
                "answered tasks, outputs disagreed in 92.3–100% of pairwise "
                "comparisons. The disagreement does not identify which method "
                "was correct, because the machine-provisional anchors were not "
                "independent Gold labels. It does show that free-form "
                "question answering can produce materially different route, "
                "optimum or hotspot descriptions from the same paper. A "
                "selective workflow makes that instability visible; an "
                "always-answer workflow can conceal it behind a quotation."
            ),
        ],
    ),
    (
        "Relation to automated LCA and literature-mining studies",
        [
            (
                "Recent work has established several useful components of this "
                "direction: structured scientific-text extraction [6], "
                "literature mining for concrete material substitutions [7], "
                "waste-to-resource relation graphs [8], and text-based LCI "
                "automation [9]. The present results suggest that these "
                "components should not be evaluated only by extraction "
                "coverage. A record that is adequate for a bibliographic graph "
                "or a descriptive search interface may still be inadequate for "
                "an executable environmental model. The 2026 review of "
                "automated LCA similarly identifies limited rigorous evidence "
                "about quality, reliability and trustworthy adoption [4]. Our "
                "study narrows that broad agenda to an intermediate quantity "
                "that can be audited without claiming a complete automated LCA: "
                "whether a reported claim retains the semantics required for "
                "reconstruction."
            ),
            (
                "This framing also clarifies what is not distinctive about the "
                "workflow. It does not claim a universal solid-waste ontology, "
                "a single simulator for every process, or a language model that "
                "can decide LCA system boundaries by itself. Its cross-process "
                "scope comes from the common evidence contract, while "
                "material-specific variables remain attached to their source "
                "conditions. That choice is less ambitious than an "
                "all-purpose waste Agent, but it is testable across unrelated "
                "process families without requiring a new field-level Gold "
                "schema for every technology."
            ),
        ],
    ),
    (
        "Limitations and alternative explanations",
        [
            (
                "Several limitations constrain interpretation. First, the 300 "
                "records were a metadata candidate pool and the 101 verified "
                "PDFs were a frozen retrieval frame, not a manually confirmed "
                "population of all original solid-waste studies. The 33 tested "
                "questions were further restricted to papers with one "
                "machine-identifiable scalar or range under the frozen "
                "question protocol. This restriction improves auditability but "
                "may exclude papers whose important results are expressed only "
                "in complex tables, curves or multi-parameter optima."
            ),
            (
                "Second, the readiness gate may be conservative. It required "
                "conditions, basis and reconstruction inputs to be explicit and "
                "evidence-linked; a human modeller might resolve some gaps "
                "from domain knowledge or from supplementary files not "
                "included in the tested source text. The PDF parser also "
                "retained page text but not a complete representation of table "
                "geometry or figure data. The zero reconstructible result "
                "should therefore be read as the yield under this source and "
                "gate definition, not as proof that no paper in the broader "
                "literature can be reconstructed."
            ),
            (
                "Third, the same model identifier was used to construct the "
                "question packets and to run the tested Agent, although the "
                "Agent could not see the packet or provisional answer. The "
                "33-item set is therefore enriched for passages that a "
                "language model could formulate as unique scalar or range "
                "questions. It is appropriate for testing the readiness gate "
                "after query-conditioned retrieval, but it does not estimate "
                "the prevalence of reusable evidence across all 101 verified "
                "full texts. The runtime page selector may also have omitted "
                "relevant context from articles that exceeded the character "
                "limit."
            ),
            (
                "Fourth, the 20-paper Reference was a post-checkpoint exploratory "
                "fixed subset and was completed by one blinded expert. There "
                "was no second assessor, inter-annotator agreement estimate or "
                "independent adjudication. The decision set had no independent "
                "human correctness labels, and its provisional anchors were "
                "machine-generated. Accordingly, this manuscript does not "
                "claim formal Agent accuracy, superiority, decision correctness "
                "or human-efficiency improvement. Finally, the model identifier, "
                "page-selection policy and source corpus are version-dependent; "
                "the reported performance should be interpreted as a frozen "
                "workflow result rather than an invariant property of all "
                "language models."
            ),
        ],
    ),
    (
        "Implications for environmental engineering practice",
        [
            (
                "For prospective LCA and related process modelling, the "
                "practical implication is straightforward. Papers intended to "
                "support reuse should report the value together with its unit "
                "or quantitative type, reference basis, material identity, "
                "operating conditions, comparator, uncertainty or replication "
                "and an evidence locator that survives extraction. Supplementary "
                "tables should preserve machine-readable rows rather than only "
                "rendered images. These reporting practices are consistent with "
                "the broader FAIR emphasis on findable, accessible, "
                "interoperable and reusable research objects [13], but they "
                "address a more specific failure observed in this study: "
                "semantic incompleteness at the point where a reported result "
                "would enter a model."
            ),
            (
                "The workflow can consequently serve as a screening layer for "
                "literature-to-model studies. It can identify which claims "
                "deserve reconstruction effort, expose missing information "
                "before an LCI is compiled, and preserve a machine-readable "
                "audit trail when it refuses to proceed. It should not be "
                "presented as a replacement for process modelling, LCA "
                "judgement or domain review. The evidence in this paper "
                "supports a narrower and more useful proposition: in "
                "heterogeneous solid-waste research, an agent that can decline "
                "unsafe reuse may be more valuable than one that maximizes the "
                "number of completed numerical answers."
            ),
        ],
    ),
]


REFERENCES = [
    (
        "1. Hellweg, S.; Benetto, E.; Huijbregts, M. A. J.; Verones, F.; "
        "Wood, R. Life-cycle assessment to guide solutions for the triple "
        "planetary crisis. Nat. Rev. Earth Environ. 2023, 4, 471–486. "
        "https://doi.org/10.1038/s43017-023-00449-2."
    ),
    (
        "2. Bisinella, V.; Schmidt, S.; Varling, A. S.; Laner, D.; "
        "Christensen, T. H. Waste LCA and the future. Waste Manag. 2024, "
        "174, 53–75. https://doi.org/10.1016/j.wasman.2023.11.021."
    ),
    (
        "3. International Organization for Standardization. ISO 14040: "
        "Environmental management—Life cycle assessment—Principles and "
        "framework. ISO: Geneva, 2006; ISO 14044: Environmental "
        "management—Life cycle assessment—Requirements and guidelines. ISO: "
        "Geneva, 2006."
    ),
    (
        "4. Preuss, N.; You, F. Automating Life Cycle Assessments through "
        "Artificial Intelligence Agents and Integrated Assessment Models. "
        "Environ. Sci. Technol. 2026, 60, 33–48. "
        "https://doi.org/10.1021/acs.est.5c14493."
    ),
    (
        "5. Cornago, S.; Ramakrishna, S.; Low, J. S. C. How can Transformers "
        "and large language models like ChatGPT help LCA practitioners? "
        "Resour. Conserv. Recycl. 2023, 196, 107062. "
        "https://doi.org/10.1016/j.resconrec.2023.107062."
    ),
    (
        "6. Dagdelen, J.; Dunn, A.; Lee, S.; Walker, N.; Rosen, A. S.; "
        "Ceder, G.; Persson, K. A.; Jain, A. Structured information "
        "extraction from scientific text with large language models. Nat. "
        "Commun. 2024, 15, 1418. "
        "https://doi.org/10.1038/s41467-024-45563-x."
    ),
    (
        "7. Duan, Y.; Tian, Y.; Ghosh, S.; Venugopal, V.; Chen, J.; Olivetti, "
        "E. A. LLM-empowered literature mining for material substitution "
        "studies in sustainable concrete. Resour. Conserv. Recycl. 2025, "
        "221, 108379. https://doi.org/10.1016/j.resconrec.2025.108379."
    ),
    (
        "8. Zhao, L.; Sun, Y.; Ren, J.; Gao, H.; Xiao, G. Construction of "
        "waste-to-resource knowledge graph for industrial symbiosis "
        "identification using large language models. Nat. Commun. 2026, "
        "17, 26. https://doi.org/10.1038/s41467-025-66599-7."
    ),
    (
        "9. Gachkar, S.; Gachkar, D.; Ghofrani, E.; García Martínez, A.; "
        "Angulo Bahón, C. Text-based algorithms for automating life cycle "
        "inventory analysis in building sector life cycle assessment studies. "
        "J. Clean. Prod. 2025, 486, 144448. "
        "https://doi.org/10.1016/j.jclepro.2024.144448."
    ),
    (
        "10. Boiko, D. A.; MacKnight, R.; Kline, B.; Gomes, G. Autonomous "
        "chemical research with large language models. Nature 2023, 624, "
        "570–578. https://doi.org/10.1038/s41586-023-06792-0."
    ),
    (
        "11. Szymanski, N. J.; Rendy, B.; Fei, Y.; Kumar, R. E.; He, T.; "
        "Milsted, D.; McDermott, M. J.; Gallant, M.; et al. An autonomous "
        "laboratory for the accelerated synthesis of inorganic materials. "
        "Nature 2023, 624, 86–91. "
        "https://doi.org/10.1038/s41586-023-06734-w."
    ),
    (
        "12. Zhu, J.-J.; Jiang, J.; Yang, M.; Ren, Z. J. ChatGPT and "
        "Environmental Research. Environ. Sci. Technol. 2023, 57, "
        "17667–17670. https://doi.org/10.1021/acs.est.3c01818."
    ),
    (
        "13. Wilkinson, M. D.; Dumontier, M.; Aalbersberg, I. J.; Appleton, "
        "G.; Axton, M.; Baak, A.; Blomberg, N.; et al. The FAIR Guiding "
        "Principles for scientific data management and stewardship. Sci. "
        "Data 2016, 3, 160018. https://doi.org/10.1038/sdata.2016.18."
    ),
    (
        "14. Priem, J.; Piwowar, H.; Orr, R. OpenAlex: A fully-open index of "
        "scholarly works, authors, venues, institutions, and concepts. "
        "arXiv 2022, arXiv:2205.01833. "
        "https://doi.org/10.48550/arXiv.2205.01833."
    ),
]


CLAIM_MAP = [
    {
        "claim_id": "I1",
        "section": "Introduction",
        "claim": "Foreground evidence is a limiting factor in prospective waste LCA and reuse.",
        "evidence": "Hellweg et al. 2023; Bisinella et al. 2024; ISO 14040/14044.",
        "status": "literature_supported",
    },
    {
        "claim_id": "I2",
        "section": "Introduction",
        "claim": "Existing LLM and agent work demonstrates extraction or workflow automation but does not make a number automatically reusable.",
        "evidence": "Preuss and You 2026; Cornago et al. 2023; Dagdelen et al. 2024; Duan et al. 2025; Zhao et al. 2026; Gachkar et al. 2025.",
        "status": "literature_synthesis",
    },
    {
        "claim_id": "M1",
        "section": "Methods",
        "claim": "The formal frame comprised 300 metadata candidates, 189 retrieval attempts and 101 byte-verified, parsed PDFs.",
        "evidence": "results/evidence_readiness_v3/discovery_audit.json; results/evidence_readiness_v3/formal_retrieval_audit.json.",
        "status": "descriptive_supported",
    },
    {
        "claim_id": "M2",
        "section": "Methods",
        "claim": "The tested input comprised 33 question–paper pairs selected by a frozen semantic uniqueness precheck.",
        "evidence": "results/evidence_readiness_v3/formal_question_uniqueness_precheck.json; configs/evidence_readiness_formal_question_construction_v1.json.",
        "status": "descriptive_supported",
    },
    {
        "claim_id": "M3",
        "section": "Methods",
        "claim": "Readiness states were assigned by deterministic code and not by the language model.",
        "evidence": "configs/evidence_readiness_contract_v1.json; src/solid_waste_lci_agent/evidence_readiness.py.",
        "status": "method_supported",
    },
    {
        "claim_id": "R1",
        "section": "Results",
        "claim": "The 33-input formal run yielded 37 source-verified quantitative claims, none reconstructible or decision-ready.",
        "evidence": "outputs/paper_results_v1/source_data/table1_study_pipeline.csv; results/evidence_readiness_v3/formal_execution_audit.json; results/evidence_readiness_v3/reconstruction_audit.json.",
        "status": "formal_null_result",
    },
    {
        "claim_id": "R2",
        "section": "Results",
        "claim": "On the exploratory 20-paper Reference, primary-value agreement was 18/20 for the Agent, 17/20 for direct LLM and 7/20 for keyword rules.",
        "evidence": "outputs/paper_results_v1/source_data/table2_exploratory_reference.csv; results/evidence_readiness_v3/exploratory_reference_statistics.json.",
        "status": "exploratory_descriptive",
    },
    {
        "claim_id": "R3",
        "section": "Results",
        "claim": "The Agent answered 13/20 decision tasks and routed 7/20 to needs review; pairwise disagreement was 92.3–100% among jointly answered tasks.",
        "evidence": "outputs/paper_results_v1/source_data/table3_decision_diagnostics.csv; outputs/paper_results_v1/source_data/table3_pairwise_disagreement.csv; results/decision_preservation_v1/decision_machine_provisional_evaluation_v2_final20.json.",
        "status": "automatic_diagnostic",
    },
    {
        "claim_id": "D1",
        "section": "Discussion",
        "claim": "Quotation recovery and numerical answer retrieval do not establish computational reusability.",
        "evidence": "Formal null readiness result plus exploratory unit/value-type results.",
        "status": "evidence_bounded_interpretation",
    },
    {
        "claim_id": "D2",
        "section": "Discussion",
        "claim": "The workflow is supported as an evidence-triage and fail-closed instrument, not as an autonomous LCA or universal solid-waste model.",
        "evidence": "Study design claim controls; formal null result; decision diagnostics; configs/evidence_readiness_robustness_study_v3.json.",
        "status": "bounded_interpretation",
    },
]


def set_run_font(
    run,
    *,
    size: float,
    bold: bool = False,
    italic: bool = False,
    color: str = INK,
) -> None:
    run.font.name = FONT
    rpr = run._element.get_or_add_rPr()
    rpr.rFonts.set(qn("w:ascii"), FONT)
    rpr.rFonts.set(qn("w:hAnsi"), FONT)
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

    for style_name, size, before, after in (
        ("Heading 1", 15, 14, 6),
        ("Heading 2", 12, 12, 4),
        ("Heading 3", 11, 8, 3),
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

    footer = section.footer.paragraphs[0]
    add_page_number(footer)


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    doc.add_heading(text, level=level)


def add_body_paragraph(doc: Document, text: str, *, italic: bool = False) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.keep_together = False
    paragraph.paragraph_format.widow_control = True
    run = paragraph.add_run(text)
    set_run_font(run, size=11, italic=italic)


def add_title_block(doc: Document) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(5)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = paragraph.add_run(TITLE)
    set_run_font(run, size=16, bold=True)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(3)
    run = paragraph.add_run(AUTHOR)
    set_run_font(run, size=11, bold=True)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run(AFFILIATION)
    set_run_font(run, size=10.5)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(12)
    run = paragraph.add_run(f"Corresponding author: {EMAIL}")
    set_run_font(run, size=10.5, italic=True, color=MUTED)


def add_abstract(doc: Document) -> None:
    add_heading(doc, "Abstract", level=1)
    add_body_paragraph(doc, ABSTRACT)
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(12)
    run = paragraph.add_run("Keywords: ")
    set_run_font(run, size=10.5, bold=True)
    run = paragraph.add_run(KEYWORDS)
    set_run_font(run, size=10.5, italic=True)


def add_figure(doc: Document, section: dict) -> None:
    image_paragraph = doc.add_paragraph()
    image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    image_paragraph.paragraph_format.space_before = Pt(8)
    image_paragraph.paragraph_format.space_after = Pt(3)
    image_paragraph.paragraph_format.keep_with_next = True
    run = image_paragraph.add_run()
    shape = run.add_picture(
        str(FIGURE_DIR / section["figure"]),
        width=Inches(section["figure_width"]),
    )
    shape._inline.docPr.set("title", section["caption"])
    shape._inline.docPr.set("descr", section["alt"])

    caption = doc.add_paragraph()
    caption.paragraph_format.space_before = Pt(0)
    caption.paragraph_format.space_after = Pt(9)
    caption.paragraph_format.line_spacing = 1.08
    caption.paragraph_format.keep_together = True
    run = caption.add_run(section["caption"])
    set_run_font(run, size=9)


def add_results(doc: Document) -> None:
    add_heading(doc, "Results", level=1)
    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(10)
    run = subtitle.add_run(
        "Numerical evidence extraction across heterogeneous solid-waste studies"
    )
    set_run_font(run, size=10.5, italic=True, color=MUTED)
    for section in RESULTS_SECTIONS:
        add_heading(doc, section["heading"], level=2)
        for text in section["paragraphs"]:
            add_body_paragraph(doc, text)
        add_figure(doc, section)


def add_methods(doc: Document) -> None:
    add_heading(doc, "Methods", level=1)
    for heading, paragraphs in METHODS_SECTIONS:
        add_heading(doc, heading, level=2)
        for text in paragraphs:
            add_body_paragraph(doc, text)


def add_discussion(doc: Document) -> None:
    add_heading(doc, "Discussion", level=1)
    for heading, paragraphs in DISCUSSION_SECTIONS:
        add_heading(doc, heading, level=2)
        for text in paragraphs:
            add_body_paragraph(doc, text)


def add_end_matter(doc: Document) -> None:
    add_heading(doc, "Data and code availability", level=1)
    add_body_paragraph(
        doc,
        "The accompanying versioned repository package contains the source "
        "code, frozen manifests, source hashes, question packets, JSON "
        "schemas, Agent and baseline run artifacts, readiness results, "
        "source-data tables, figure-generation scripts, exact prompts and the "
        "claim–evidence map used for this manuscript. The repository is "
        f"available at {REPOSITORY_URL}, and the code is distributed under "
        "the MIT License. Source PDFs, ecoinvent content and other licensed "
        "databases are not redistributed; source identifiers and SHA-256 "
        "hashes support verification against lawfully obtained local copies. "
        "The exact model identifier, decoding settings and frozen input "
        "manifests are recorded in the configuration files.",
    )
    add_heading(doc, "Reporting boundaries", level=1)
    add_body_paragraph(
        doc,
        "The executed study does not support claims of universal solid-waste "
        "coverage, fully automated LCA, formal Agent superiority, decision "
        "correctness, human-efficiency improvement or downstream predictive "
        "utility. The exploratory Reference and the decision diagnostics are "
        "reported with their fixed-subset and machine-provisional limitations.",
    )
    add_heading(doc, "References", level=1)
    for ref in REFERENCES:
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.left_indent = Inches(0.0)
        paragraph.paragraph_format.first_line_indent = Inches(0.0)
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.line_spacing = 1.0
        run = paragraph.add_run(ref)
        set_run_font(run, size=8.8)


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
    add_title_block(doc)
    add_abstract(doc)

    add_heading(doc, "Introduction", level=1)
    for text in INTRODUCTION:
        add_body_paragraph(doc, text)

    add_methods(doc)
    add_results(doc)
    add_discussion(doc)
    add_end_matter(doc)

    properties = doc.core_properties
    properties.title = TITLE
    properties.subject = (
        "Empirical evidence-readiness assessment of a solid-waste "
        "literature Agent"
    )
    properties.author = AUTHOR
    properties.keywords = (
        "solid waste; literature extraction; evidence readiness; "
        "reconstruction; abstention; life-cycle inventory"
    )
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    write_claim_map()
    print(OUTPUT)
    print(CLAIM_MAP_OUTPUT)


if __name__ == "__main__":
    build()
