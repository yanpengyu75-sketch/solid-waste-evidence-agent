import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const source = path.join(repo, "outputs/paper_results_v1/source_data");
const outputDir = path.join(repo, "outputs/paper_results_v1");
const outputPath = path.join(outputDir, "paper_results_tables_v1.xlsx");
const previewDir = path.join("/tmp/codex-paper-results-v1", "previews");

const csvSheets = [
  ["table1_study_pipeline.csv", "Table 1"],
  ["table2_exploratory_reference.csv", "Table 2"],
  ["table3_decision_diagnostics.csv", "Table 3"],
  ["table3_pairwise_disagreement.csv", "Disagreement"],
  ["table_s1_decision_composition.csv", "Composition"],
  ["table_s1_formal_agent_items.csv", "Agent items"],
  ["table_s1_decision_item_matrix.csv", "Decision matrix"],
];

const wb = Workbook.create();
const overview = wb.worksheets.add("Overview");

for (const [file, sheetName] of csvSheets) {
  const csvText = await fs.readFile(path.join(source, file), "utf8");
  const csvWorkbook = await Workbook.fromCSV(csvText, { sheetName });
  const csvSheet = csvWorkbook.worksheets.getItem(sheetName);
  const values = csvSheet.getUsedRange().values.map((row) =>
    row.map((value) => {
      if (typeof value !== "string") return value;
      const trimmed = value.trim();
      if (/^-?(?:\d+\.?\d*|\.\d+)$/.test(trimmed)) return Number(trimmed);
      return value;
    }),
  );
  const targetSheet = wb.worksheets.add(sheetName);
  if (values.length > 0 && (values[0]?.length ?? 0) > 0) {
    targetSheet
      .getRangeByIndexes(0, 0, values.length, values[0].length)
      .values = values;
  }
}

overview.mergeCells("A1:H1");
overview.getRange("A1").values = [["Paper results summary — evidence-linked solid-waste Agent"]];
overview.getRange("A2:H2").merge();
overview.getRange("A2").values = [[
  "Automatic-first results package. The 20-paper Reference is exploratory; the decision-preservation run is diagnostic only.",
]];
overview.getRange("A4:H4").values = [[
  "Key metric", "Value", "Interpretation", "Source", "Key metric", "Value", "Interpretation", "Source",
]];
overview.getRange("A5:D8").values = [
  ["Agent primary-value accuracy", null, "Exploratory descriptive; n=20", "Table 2"],
  ["Agent unsafe-answer fraction", null, "Lower is safer; not accuracy", "Table 2"],
  ["Agent decision-task coverage", null, "Automatic diagnostic; n=20", "Table 3"],
  ["New human rows required before writing", 0, "Optional decision Reference only", "Evaluation policy v2"],
];
overview.getRange("E5:H8").values = [
  ["Formal Agent input pairs", 33, "Six process families", "Table 1"],
  ["Evidence-verified claims", 37, "Deterministic source check passed", "Table 1"],
  ["Reconstructible claims", 0, "Fail-closed result", "Table 1"],
  ["Decision-ready claims", 0, "Stress-testing gate", "Table 1"],
];
overview.getRange("B5").formulas = [["='Table 2'!E2"]];
overview.getRange("B6").formulas = [["='Table 2'!M2"]];
overview.getRange("B7").formulas = [["='Table 3'!F2"]];
overview.getRange("A10:H10").merge();
overview.getRange("A10").values = [[
  "Claim boundary: the fixed 20-paper human Reference supports exploratory descriptive accuracy only. The decision-preservation 20-item run supports coverage, abstention, quote verification and method disagreement diagnostics; it does not establish formal decision accuracy or method superiority.",
]];
overview.getRange("A12:H12").values = [[
  "Outputs", "Location", "Role", "Status", "Outputs", "Location", "Role", "Status",
]];
overview.getRange("A13:H15").values = [
  ["Figure 1", "figures/Figure_1_study_flow_and_fail_closed.*", "Study flow and fail-closed gate", "ready",
    "Figure 2", "figures/Figure_2_exploratory_reference_evaluation.*", "Reference performance", "ready"],
  ["Figure 3", "figures/Figure_3_decision_diagnostics.*", "Automatic decision diagnostics", "ready",
    "Source data", "source_data/*.csv", "Machine-readable inputs", "ready"],
  ["Word Results", "paper_results_tables_and_legends_v1.docx", "Tables, prose and legends", "ready",
    "Policy", "configs/minimal_human_agent_evaluation_v2.json", "Human-work policy", "frozen"],
];

function styleHeader(rangeObj, fill = "#0F4D92") {
  rangeObj.format = {
    fill,
    font: { bold: true, color: "#FFFFFF" },
    horizontalAlignment: "center",
    verticalAlignment: "center",
    wrapText: true,
  };
  rangeObj.format.borders = { preset: "all", style: "thin", color: "#D9E2F3" };
}

function styleDataSheet(sheetName) {
  const sheet = wb.worksheets.getItem(sheetName);
  const used = sheet.getUsedRange();
  const values = used.values;
  const rows = values.length;
  const cols = values[0]?.length ?? 1;
  const endCol = String.fromCharCode(64 + cols);
  styleHeader(sheet.getRange(`A1:${endCol}1`));
  sheet.getRange(`A1:${endCol}${rows}`).format.wrapText = true;
  sheet.getRange(`A1:${endCol}${rows}`).format.verticalAlignment = "center";
  sheet.getRange(`A1:${endCol}${rows}`).format.borders = {
    insideHorizontal: { style: "thin", color: "#E2E8F0" },
    bottom: { style: "thin", color: "#CBD5E1" },
  };
  sheet.freezePanes.freezeRows(1);
  sheet.showGridLines = false;

  if (sheetName === "Table 1") {
    [34, 14, 12, 18, 38].forEach((width, c) => {
      sheet.getRangeByIndexes(0, c, rows, 1).format.columnWidth = width;
    });
    sheet.getRange("C2:C10").format.numberFormat = "0";
    sheet.getRange("C2:C10").format.horizontalAlignment = "right";
    sheet.getRange("A2:E10").format.rowHeight = 34;
  }
  if (sheetName === "Table 2") {
    [18, 18, 10, 14, 18, 20, 20, 18, 16, 16, 20, 18, 20, 20, 20].forEach((width, c) => {
      sheet.getRangeByIndexes(0, c, rows, 1).format.columnWidth = width;
    });
    for (const col of ["C", "D", "L"]) sheet.getRange(`${col}2:${col}4`).format.numberFormat = "0";
    for (const col of ["E", "F", "G", "H", "I", "J", "K", "M", "N", "O"]) {
      sheet.getRange(`${col}2:${col}4`).format.numberFormat = "0.0%";
    }
    sheet.getRange("C2:O4").format.horizontalAlignment = "right";
    sheet.getRange("A2:O4").format.rowHeight = 24;
  }
  if (sheetName === "Table 3") {
    [18, 18, 10, 14, 16, 14, 16, 22, 22, 26, 25, 28].forEach((width, c) => {
      sheet.getRangeByIndexes(0, c, rows, 1).format.columnWidth = width;
    });
    for (const col of ["C", "D", "E", "H", "J"]) {
      sheet.getRange(`${col}2:${col}4`).format.numberFormat = "0";
    }
    for (const col of ["F", "G", "I", "K", "L"]) {
      sheet.getRange(`${col}2:${col}4`).format.numberFormat = "0.0%";
    }
    sheet.getRange("C2:L4").format.horizontalAlignment = "right";
    sheet.getRange("A2:L4").format.rowHeight = 24;
  }
  if (sheetName === "Disagreement") {
    [28, 16, 16, 20, 34].forEach((width, c) => {
      sheet.getRangeByIndexes(0, c, rows, 1).format.columnWidth = width;
    });
    sheet.getRange("B2:C4").format.numberFormat = "0";
    sheet.getRange("D2:D4").format.numberFormat = "0.0%";
    sheet.getRange("B2:D4").format.horizontalAlignment = "right";
    sheet.getRange("A2:E4").format.rowHeight = 28;
  }
  if (sheetName === "Composition") {
    [20, 30, 42, 12].forEach((width, c) => {
      sheet.getRangeByIndexes(0, c, rows, 1).format.columnWidth = width;
    });
    sheet.getRange("D2:D12").format.numberFormat = "0";
    sheet.getRange("D2:D12").format.horizontalAlignment = "right";
    sheet.getRange("A2:D12").format.rowHeight = 28;
  }
  if (sheetName === "Agent items") {
    [10, 38, 25, 34, 16, 18, 24, 24, 20].forEach((width, c) => {
      sheet.getRangeByIndexes(0, c, rows, 1).format.columnWidth = width;
    });
    for (const col of ["A", "F", "G", "H", "I"]) {
      sheet.getRange(`${col}2:${col}${rows}`).format.numberFormat = "0";
      sheet.getRange(`${col}2:${col}${rows}`).format.horizontalAlignment = "right";
    }
    sheet.getRange(`A2:I${rows}`).format.rowHeight = 30;
  }
  if (sheetName === "Decision matrix") {
    [10, 38, 25, 34, 18, 20, 18, 18, 18, 22, 26, 14].forEach((width, c) => {
      sheet.getRangeByIndexes(0, c, rows, 1).format.columnWidth = width;
    });
    sheet.getRange(`A2:A${rows}`).format.numberFormat = "0";
    sheet.getRange(`L2:L${rows}`).format.numberFormat = "0.00";
    sheet.getRange(`A2:A${rows}`).format.horizontalAlignment = "right";
    sheet.getRange(`L2:L${rows}`).format.horizontalAlignment = "right";
    sheet.getRange(`A2:L${rows}`).format.rowHeight = 30;
  }
  sheet.getRange(`A1:${endCol}1`).format.rowHeight =
    ["Table 2", "Table 3", "Agent items", "Decision matrix"].includes(sheetName)
      ? 58
      : 36;
}

overview.getRange("A1:H1").format = {
  fill: "#0B2545",
  font: { bold: true, color: "#FFFFFF", size: 16 },
  horizontalAlignment: "left",
  verticalAlignment: "center",
};
overview.getRange("A2:H2").format = {
  fill: "#E8EEF5",
  font: { italic: true, color: "#4D4D4D" },
  wrapText: true,
};
styleHeader(overview.getRange("A4:H4"));
styleHeader(overview.getRange("A12:H12"), "#42949E");
overview.getRange("A5:H8").format = {
  wrapText: true,
  verticalAlignment: "center",
  borders: {
    insideHorizontal: { style: "thin", color: "#D9E2F3" },
    insideVertical: { style: "thin", color: "#E2E8F0" },
    bottom: { style: "thin", color: "#CBD5E1" },
  },
};
overview.getRange("B5:B7").format.numberFormat = "0.0%";
overview.getRange("B8").format.numberFormat = "0";
overview.getRange("A10:H10").format = {
  fill: "#F4F6F9",
  font: { color: "#4D4D4D" },
  wrapText: true,
  borders: { preset: "outside", style: "thin", color: "#CBD5E1" },
};
overview.getRange("A13:H15").format = {
  wrapText: true,
  verticalAlignment: "center",
  borders: {
    insideHorizontal: { style: "thin", color: "#D9D9D9" },
    insideVertical: { style: "thin", color: "#E2E8F0" },
    bottom: { style: "thin", color: "#CBD5E1" },
  },
};
for (const col of ["A", "C", "E", "G"]) overview.getRange(`${col}1:${col}15`).format.columnWidth = 29;
for (const col of ["B", "D", "F", "H"]) overview.getRange(`${col}1:${col}15`).format.columnWidth = 25;
overview.getRange("A1:H15").format.autofitRows();
overview.getRange("A1:H1").format.rowHeight = 30;
overview.getRange("A2:H2").format.rowHeight = 28;
overview.getRange("A4:H4").format.rowHeight = 28;
overview.getRange("A5:H8").format.rowHeight = 42;
overview.getRange("A10:H10").format.rowHeight = 48;
overview.getRange("A12:H12").format.rowHeight = 28;
overview.getRange("A13:H15").format.rowHeight = 42;
overview.freezePanes.freezeRows(4);
overview.showGridLines = false;

for (const [, sheetName] of csvSheets) styleDataSheet(sheetName);

await fs.mkdir(outputDir, { recursive: true });
await fs.mkdir(previewDir, { recursive: true });
const previewSheets = [
  "Overview",
  "Table 1",
  "Table 2",
  "Table 3",
  "Disagreement",
  "Composition",
  "Agent items",
  "Decision matrix",
];
for (const sheetName of previewSheets) {
  const preview = await wb.render({
    sheetName,
    autoCrop: "all",
    scale: 1,
    format: "png",
  });
  await fs.writeFile(
    path.join(previewDir, `${sheetName.replaceAll(" ", "_")}.png`),
    new Uint8Array(await preview.arrayBuffer()),
  );
}
const overviewCheck = await wb.inspect({
  kind: "table",
  sheetId: "Overview",
  range: "A1:H15",
  include: "values,formulas",
  tableMaxRows: 15,
  tableMaxCols: 8,
  maxChars: 8000,
});
const errorCheck = await wb.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "final formula error scan",
  maxChars: 4000,
});
await fs.writeFile(
  path.join("/tmp/codex-paper-results-v1", "workbook_qa.txt"),
  `${overviewCheck.ndjson}\n${errorCheck.ndjson}\n`,
  "utf8",
);
const xlsx = await SpreadsheetFile.exportXlsx(wb);
await xlsx.save(outputPath);
console.log(JSON.stringify({ outputPath, previewDir }, null, 2));
