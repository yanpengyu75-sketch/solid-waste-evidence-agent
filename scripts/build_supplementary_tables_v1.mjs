import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const outputDir = path.join(root, "outputs", "supplementary_information_v1");
const machineDir = path.join(outputDir, "supplementary_machine_readable");
const previewDir = path.join(outputDir, "_xlsx_qa");
const outputPath = path.join(outputDir, "Supplementary_Tables_v1.xlsx");

await fs.mkdir(outputDir, { recursive: true });
await fs.mkdir(previewDir, { recursive: true });

const workbook = Workbook.create();
const readme = workbook.worksheets.add("README");
readme.showGridLines = false;
readme.getRange("A1:F1").merge();
readme.getRange("A1").values = [[
  "Supplementary Tables — evidence-readiness study",
]];
readme.getRange("A1:F1").format = {
  fill: "#17365D",
  font: { bold: true, color: "#FFFFFF", size: 16 },
  verticalAlignment: "center",
};
readme.getRange("A2:F2").merge();
readme.getRange("A2").values = [[
  "Machine-readable tables supporting the frozen cross-process Agent experiment",
]];
readme.getRange("A2:F2").format = {
  font: { italic: true, color: "#44546A", size: 11 },
};
readme.getRange("A4:B12").values = [
  ["Item", "Value"],
  ["Verified full texts", 101],
  ["Frozen Agent inputs", 33],
  ["Quantitative claims", 37],
  ["Source-verified outcome quotations", 37],
  ["Reconstructible claims", 0],
  ["Decision-ready claims", 0],
  ["Exploratory Reference papers", 20],
  ["Decision-diagnostic papers", 20],
];
readme.getRange("A4:B4").format = {
  fill: "#D9E2F3",
  font: { bold: true, color: "#17365D" },
  borders: { preset: "outside", style: "thin", color: "#A6A6A6" },
};
readme.getRange("A5:B12").format = {
  borders: {
    insideHorizontal: { style: "thin", color: "#D9D9D9" },
    bottom: { style: "thin", color: "#A6A6A6" },
  },
};
readme.getRange("A14:F14").merge();
readme.getRange("A14").values = [[
  "Claim boundary",
]];
readme.getRange("A14:F14").format = {
  fill: "#FFF2CC",
  font: { bold: true, color: "#7F6000" },
};
readme.getRange("A15:F18").merge();
readme.getRange("A15").values = [[
  "The 20-paper Reference is a single-expert, blinded, post-checkpoint exploratory fixed subset. "
  + "Decision anchors are machine-provisional and are not Gold labels. These tables do not support "
  + "confirmatory Agent superiority, universal solid-waste coverage, decision correctness or fully automated LCA.",
]];
readme.getRange("A15:F18").format = {
  fill: "#FFFDF4",
  font: { color: "#444444", size: 10 },
  wrapText: true,
  verticalAlignment: "top",
};
readme.getRange("A20:F20").merge();
readme.getRange("A20").values = [[
  "Workbook organization",
]];
readme.getRange("A20:F20").format = {
  fill: "#D9E2F3",
  font: { bold: true, color: "#17365D" },
};
readme.getRange("A21:F32").values = [
  ["Sheet", "Role", "", "", "", ""],
  ["Study_Flow", "Successive corpus and evidence-processing counts", "", "", "", ""],
  ["Verified_Fulltexts", "101 hash-verified and parsed PDFs", "", "", "", ""],
  ["Agent_Inputs", "33 frozen question–paper pairs", "", "", "", ""],
  ["Claims", "37 quantitative claim records", "", "", "", ""],
  ["Blockers", "One row per deterministic readiness blocker", "", "", "", ""],
  ["Conditions", "Evidence-linked reported conditions", "", "", "", ""],
  ["Agent_Items", "Paper-level formal Agent status", "", "", "", ""],
  ["Reference_Summary", "Exploratory 20-paper method summary", "", "", "", ""],
  ["Reference_Items", "Item-level 20 × 3 method evaluation", "", "", "", ""],
  ["Decision_Items", "Item-level 20 × 3 decision diagnostics", "", "", "", ""],
  ["Claim_Map", "Manuscript claim–evidence controls", "", "", "", ""],
];
readme.getRange("A21:F21").format = {
  fill: "#E2F0D9",
  font: { bold: true, color: "#375623" },
};
readme.getRange("A21:F32").format.wrapText = true;
readme.getRange("A1:F32").format.verticalAlignment = "center";
readme.getRange("A1:F32").format.rowHeight = 20;
readme.getRange("A1:F1").format.rowHeight = 30;
readme.getRange("A15:F18").format.rowHeight = 28;
readme.getRange("A:A").format.columnWidth = 26;
readme.getRange("B:B").format.columnWidth = 65;
readme.getRange("C:F").format.columnWidth = 4;
readme.freezePanes.freezeRows(2);

const sheetNames = [
  "Study_Flow",
  "Verified_Fulltexts",
  "Agent_Inputs",
  "Claims",
  "Blockers",
  "Conditions",
  "Agent_Items",
  "Reference_Summary",
  "Reference_Items",
  "Decision_Items",
  "Claim_Map",
];
const workbookPayload = JSON.parse(
  await fs.readFile(
    path.join(machineDir, "supplementary_workbook_payload.json"),
    "utf8",
  ),
);

const widthBySheet = {
  Study_Flow: [25, 18, 10, 18, 32],
  Verified_Fulltexts: [34, 26, 60, 34, 20, 14, 46, 12, 66, 12, 16, 14, 14, 40, 14],
  Agent_Inputs: [34, 26, 60, 34, 46, 66, 75, 12, 14, 18, 22],
  Claims: [34, 26, 55, 32, 70, 16, 14, 14, 55, 45, 45, 16, 28, 18, 28, 12, 30, 20, 75],
  Blockers: [34, 14, 32, 46],
  Conditions: [34, 14, 14, 35, 24, 18, 24, 12, 28, 75, 16],
  Agent_Items: [12, 34, 32, 28, 16, 18, 20, 22, 18],
  Reference_Summary: [18, 16, 10, 18, 18, 18, 18, 16, 16, 16, 18, 20, 18, 18, 18],
  Reference_Items: [34, 18, 24, 18, 16, 18, 18, 18, 18, 18, 18, 18],
  Decision_Items: [34, 18, 24, 18, 18, 18, 18, 18, 18, 35, 24, 18, 18],
  Claim_Map: [10, 18, 70, 75, 24],
};

function columnLetter(index) {
  let n = index + 1;
  let result = "";
  while (n > 0) {
    n -= 1;
    result = String.fromCharCode(65 + (n % 26)) + result;
    n = Math.floor(n / 26);
  }
  return result;
}

for (const sheetName of sheetNames) {
  const matrix = workbookPayload[sheetName];
  const sheet = workbook.worksheets.add(sheetName);
  if (matrix.length > 0 && matrix[0].length > 0) {
    sheet.getRangeByIndexes(
      0,
      0,
      matrix.length,
      matrix[0].length,
    ).values = matrix;
  }
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(1);
  const used = sheet.getUsedRange(true);
  const rows = used.rowCount;
  const cols = used.columnCount;
  const lastColumn = columnLetter(cols - 1);
  const fullRange = sheet.getRange(`A1:${lastColumn}${rows}`);
  fullRange.format.font = { name: "Arial", size: 9, color: "#222222" };
  fullRange.format.verticalAlignment = "top";
  fullRange.format.wrapText = true;
  const header = sheet.getRange(`A1:${lastColumn}1`);
  header.format = {
    fill: "#17365D",
    font: { bold: true, color: "#FFFFFF", size: 9 },
    verticalAlignment: "center",
    wrapText: true,
    borders: { preset: "outside", style: "thin", color: "#7F8FA6" },
  };
  header.format.rowHeight = 30;
  if (rows > 1) {
    sheet.getRange(`A2:${lastColumn}${rows}`).format.borders = {
      insideHorizontal: { style: "thin", color: "#E7E6E6" },
      bottom: { style: "thin", color: "#D9D9D9" },
    };
  }
  const widths = widthBySheet[sheetName] || [];
  for (let c = 0; c < cols; c += 1) {
    const width = widths[c] || 18;
    sheet.getRange(`${columnLetter(c)}:${columnLetter(c)}`).format.columnWidth =
      Math.min(width, 75);
  }
}

for (const sheetName of ["README", ...sheetNames]) {
  const sheet = workbook.worksheets.getItem(sheetName);
  const used = sheet.getUsedRange(true);
  const maxRows = Math.min(used.rowCount, 26);
  const maxCols = Math.min(used.columnCount, 12);
  const range = `A1:${columnLetter(maxCols - 1)}${maxRows}`;
  const preview = await workbook.render({
    sheetName,
    range,
    scale: 1,
    format: "png",
  });
  await fs.writeFile(
    path.join(previewDir, `${sheetName}.png`),
    new Uint8Array(await preview.arrayBuffer()),
  );
}

const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "supplementary workbook formula error scan",
});
console.log(errors.ndjson);

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
console.log(outputPath);
