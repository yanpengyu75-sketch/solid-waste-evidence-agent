import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const [inputPath, outputPath, previewDir] = process.argv.slice(2);
if (!inputPath || !outputPath || !previewDir) {
  throw new Error("usage: builder INPUT_JSON_OR_CSV OUTPUT_XLSX PREVIEW_DIR");
}

function parseCsv(text) {
  const parsed = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (quoted) {
      if (char === '"' && text[index + 1] === '"') {
        field += '"';
        index += 1;
      } else if (char === '"') {
        quoted = false;
      } else {
        field += char;
      }
    } else if (char === '"') {
      quoted = true;
    } else if (char === ",") {
      row.push(field);
      field = "";
    } else if (char === "\n") {
      row.push(field.replace(/\r$/, ""));
      parsed.push(row);
      row = [];
      field = "";
    } else {
      field += char;
    }
  }
  if (field || row.length) {
    row.push(field.replace(/\r$/, ""));
    parsed.push(row);
  }
  const [headers, ...data] = parsed.filter(
    (cells) => cells.some((cell) => cell !== ""),
  );
  return data.map((cells) => Object.fromEntries(
    headers.map((header, index) => [header, cells[index] ?? ""]),
  ));
}

const inputText = await fs.readFile(inputPath, "utf8");
const rows = inputPath.toLowerCase().endsWith(".json")
  ? JSON.parse(inputText)
  : parseCsv(inputText);
const workbook = Workbook.create();
const summary = workbook.worksheets.add("说明与进度");
const reference = workbook.worksheets.add("人工Reference");
const codebook = workbook.worksheets.add("纳排标准");
for (const sheet of [summary, reference, codebook]) {
  sheet.showGridLines = false;
}

const navy = "#17365D";
const blue = "#D9EAF7";
const lightBlue = "#EDF5FB";
const green = "#E2F0D9";
const amber = "#FFF2CC";
const red = "#FCE4D6";
const gray = "#E7E6E6";
const border = "#B7C9D6";

summary.getRange("A1:H1").merge();
summary.getRange("A1").values = [["20篇盲化全文筛选人工Reference包"]];
summary.getRange("A1:H1").format = {
  fill: navy,
  font: { bold: true, color: "#FFFFFF", size: 16 },
  horizontalAlignment: "center",
  verticalAlignment: "center",
};
summary.getRange("A1:H1").format.rowHeight = 30;
summary.getRange("A3:B9").values = [
  ["用途", "只用于评价全文纳入筛选器；不是抽取Gold、RQ1或下游sealed test"],
  ["标注方式", "不查看任何机器预测，逐篇阅读全文和必要的补充材料"],
  ["当前设计", "single-expert blinded reference annotation（如仅一名合格人员）"],
  ["必须填写", "Reference decision；include时填写配合比和28 d证据定位；exclude时填写主排除原因"],
  ["允许不确定", "补充材料缺失、图表需数字化或语义仍不确定时选择 uncertain"],
  ["禁止事项", "不得根据Agent JSON或机器候选结果反向填写本表"],
  ["元数据提示", "Waste class来自机器检索元数据，仅作导航，未经人工核验，不得作为纳排依据"],
];
summary.getRange("A3:A9").format = {
  fill: blue,
  font: { bold: true, color: navy },
  verticalAlignment: "top",
};
summary.getRange("B3:B9").format = {
  fill: "#FFFFFF",
  wrapText: true,
  verticalAlignment: "top",
};
summary.getRange("A3:B9").format.borders = {
  preset: "all",
  style: "thin",
  color: border,
};
summary.getRange("D3:E8").values = [
  ["冻结论文数", rows.length],
  ["已填写决定", null],
  ["Include", null],
  ["Exclude", null],
  ["Uncertain", null],
  ["尚未填写", null],
];
summary.getRange("E4").formulas = [[
  "=COUNTIF('人工Reference'!$F$2:$F$21,\"include\")+COUNTIF('人工Reference'!$F$2:$F$21,\"exclude\")+COUNTIF('人工Reference'!$F$2:$F$21,\"uncertain\")"
]];
summary.getRange("E5").formulas = [["=COUNTIF('人工Reference'!$F$2:$F$21,\"include\")"]];
summary.getRange("E6").formulas = [["=COUNTIF('人工Reference'!$F$2:$F$21,\"exclude\")"]];
summary.getRange("E7").formulas = [["=COUNTIF('人工Reference'!$F$2:$F$21,\"uncertain\")"]];
summary.getRange("E8").formulas = [["=E3-E4"]];
summary.getRange("D3:D8").format = {
  fill: gray,
  font: { bold: true, color: navy },
};
summary.getRange("E3:E8").format = {
  fill: lightBlue,
  font: { bold: true, color: navy },
  horizontalAlignment: "center",
  numberFormat: "0",
};
summary.getRange("D3:E8").format.borders = {
  preset: "all",
  style: "thin",
  color: border,
};
summary.getRange("A11:H11").merge();
summary.getRange("A11").values = [[
  "完成20篇并冻结文件hash后，评分脚本才会计算混淆矩阵、precision、recall和F1。"
]];
summary.getRange("A11:H11").format = {
  fill: amber,
  font: { bold: true, color: "#7F6000" },
  wrapText: true,
};
summary.getRange("A:A").format.columnWidth = 18;
summary.getRange("B:B").format.columnWidth = 62;
summary.getRange("C:C").format.columnWidth = 3;
summary.getRange("D:D").format.columnWidth = 18;
summary.getRange("E:E").format.columnWidth = 14;

const headers = [
  "Paper ID",
  "DOI",
  "Title",
  "Waste class (metadata; unverified)",
  "Local PDF path",
  "Reference decision",
  "Primary exclusion reason",
  "Mixture evidence locator",
  "28 d strength evidence locator",
  "Decision evidence quote",
  "Annotator ID",
  "Annotation date",
  "Notes",
  "Completion check",
];
reference.getRange(`A1:N1`).values = [headers];
reference.getRange("A1:N1").format = {
  fill: navy,
  font: { bold: true, color: "#FFFFFF" },
  horizontalAlignment: "center",
  verticalAlignment: "center",
  wrapText: true,
};
const data = rows.map((row) => [
  row.paper_id,
  row.doi,
  row.title,
  row.waste_class,
  row.source_path,
  "",
  "",
  "",
  "",
  "",
  "",
  null,
  "",
  null,
]);
reference.getRange(`A2:N${rows.length + 1}`).values = data;
for (let row = 2; row <= rows.length + 1; row += 1) {
  reference.getRange(`N${row}`).formulas = [[
    `=IF(F${row}="","未完成",IF(F${row}="include",IF(AND(H${row}<>"",I${row}<>"",J${row}<>""),"完成","缺证据"),IF(F${row}="exclude",IF(AND(G${row}<>"",J${row}<>""),"完成","缺证据"),IF(F${row}="uncertain",IF(J${row}<>"","完成","缺证据"),"未完成"))))`
  ]];
}
reference.getRange(`F2:F${rows.length + 1}`).dataValidation = {
  rule: { type: "list", values: ["include", "exclude", "uncertain"] },
};
reference.getRange(`G2:G${rows.length + 1}`).dataValidation = {
  rule: {
    type: "list",
    values: [
      "review_or_perspective",
      "secondary_prediction_or_database_reanalysis",
      "not_solid_waste_input",
      "not_cementitious_paste_mortar_or_concrete",
      "geotechnical_backfill_roadbase_or_soil",
      "mixture_composition_unavailable",
      "curing_information_unavailable",
      "28d_compressive_strength_unavailable",
      "fulltext_or_supplement_incomplete",
      "duplicate_or_overlapping_dataset",
      "other_out_of_scope",
    ],
  },
};
reference.getRange(`L2:L${rows.length + 1}`).format.numberFormat = "yyyy-mm-dd";
reference.freezePanes.freezeRows(1);
reference.freezePanes.freezeColumns(2);
reference.getRange(`A1:N${rows.length + 1}`).format.borders = {
  insideHorizontal: { style: "thin", color: "#D9E2F3" },
  bottom: { style: "thin", color: border },
};
reference.getRange(`F2:M${rows.length + 1}`).format.fill = "#FFFDF2";
reference.getRange(`A2:E${rows.length + 1}`).format.fill = "#F7F9FB";
reference.getRange(`N2:N${rows.length + 1}`).format.fill = gray;
reference.getRange(`A2:N${rows.length + 1}`).format.verticalAlignment = "top";
reference.getRange(`A2:N${rows.length + 1}`).format.wrapText = true;
reference.getRange("A:A").format.columnWidth = 26;
reference.getRange("B:B").format.columnWidth = 26;
reference.getRange("C:C").format.columnWidth = 48;
reference.getRange("D:D").format.columnWidth = 22;
reference.getRange("E:E").format.columnWidth = 54;
reference.getRange("F:F").format.columnWidth = 18;
reference.getRange("G:G").format.columnWidth = 38;
reference.getRange("H:I").format.columnWidth = 26;
reference.getRange("J:J").format.columnWidth = 58;
reference.getRange("K:K").format.columnWidth = 16;
reference.getRange("L:L").format.columnWidth = 14;
reference.getRange("M:M").format.columnWidth = 30;
reference.getRange("N:N").format.columnWidth = 16;
reference.getRange(`F2:F${rows.length + 1}`).conditionalFormats.add(
  "containsText",
  { text: "include", format: { fill: green, font: { color: "#375623" } } },
);
reference.getRange(`F2:F${rows.length + 1}`).conditionalFormats.add(
  "containsText",
  { text: "exclude", format: { fill: red, font: { color: "#9C0006" } } },
);
reference.getRange(`F2:F${rows.length + 1}`).conditionalFormats.add(
  "containsText",
  { text: "uncertain", format: { fill: amber, font: { color: "#7F6000" } } },
);
reference.getRange(`N2:N${rows.length + 1}`).conditionalFormats.add(
  "containsText",
  { text: "缺", format: { fill: red, font: { color: "#9C0006", bold: true } } },
);

codebook.getRange("A1:D1").merge();
codebook.getRange("A1").values = [["冻结纳入与排除标准"]];
codebook.getRange("A1:D1").format = {
  fill: navy,
  font: { bold: true, color: "#FFFFFF", size: 15 },
  horizontalAlignment: "center",
};
codebook.getRange("A3:B9").values = [
  ["Include条件", "必须全部满足"],
  ["1", "原始实验研究，不是综述或二手数据库/预测再分析"],
  ["2", "至少一种工业、采矿、农业、市政或建筑来源固废进入胶凝体系"],
  ["3", "产品是paste、mortar或concrete，不是土体、路基、回填或结构构件"],
  ["4", "能从正文或补充材料恢复配合比"],
  ["5", "养护龄期和制度能与配方对应"],
  ["6", "有表格、文本或可记录数字化的28 d抗压强度"],
];
codebook.getRange("A3:A9").format = { fill: blue, font: { bold: true, color: navy } };
codebook.getRange("A3:B9").format.borders = { preset: "all", style: "thin", color: border };
const reasons = [
  ["Exclusion code", "含义"],
  ["review_or_perspective", "综述、观点或展望"],
  ["secondary_prediction_or_database_reanalysis", "二手预测或数据库再分析"],
  ["not_solid_waste_input", "没有符合定义的固废输入"],
  ["not_cementitious_paste_mortar_or_concrete", "不是浆体、砂浆或混凝土"],
  ["geotechnical_backfill_roadbase_or_soil", "土工、回填、路基或土体研究"],
  ["mixture_composition_unavailable", "无法恢复配合比"],
  ["curing_information_unavailable", "养护信息无法与配方关联"],
  ["28d_compressive_strength_unavailable", "没有可用28 d抗压强度"],
  ["fulltext_or_supplement_incomplete", "全文或补充材料不完整"],
  ["duplicate_or_overlapping_dataset", "重复或重叠数据集"],
  ["other_out_of_scope", "其他超出冻结范围的原因"],
];
codebook.getRange(`A12:B${11 + reasons.length}`).values = reasons;
codebook.getRange("A12:B12").format = {
  fill: navy,
  font: { bold: true, color: "#FFFFFF" },
};
codebook.getRange(`A12:B${11 + reasons.length}`).format.borders = {
  preset: "all",
  style: "thin",
  color: border,
};
codebook.getRange("A:A").format.columnWidth = 46;
codebook.getRange("B:B").format.columnWidth = 68;
codebook.getRange(`A1:B${11 + reasons.length}`).format.wrapText = true;

await fs.mkdir(path.dirname(outputPath), { recursive: true });
await fs.mkdir(previewDir, { recursive: true });
for (const sheetName of ["说明与进度", "人工Reference", "纳排标准"]) {
  const preview = await workbook.render({
    sheetName,
    autoCrop: "all",
    scale: 1,
    format: "png",
  });
  await fs.writeFile(
    path.join(previewDir, `${sheetName}.png`),
    new Uint8Array(await preview.arrayBuffer()),
  );
}
const inspect = await workbook.inspect({
  kind: "table",
  range: "说明与进度!A1:E11",
  include: "values,formulas",
  tableMaxRows: 12,
  tableMaxCols: 8,
});
console.log(inspect.ndjson);
const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "final formula error scan",
});
console.log(errors.ndjson);
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
console.log(outputPath);
