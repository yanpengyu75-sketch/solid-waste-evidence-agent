from __future__ import annotations

import csv
import json
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports' / '背景数据库与下游验证阶段报告_20260713.docx'
CHART = ROOT / 'results' / 'background_factor_sensitivity_gpc.png'

BLUE = '2F5597'
DARK = '1F3A5F'
LIGHT = 'E8EEF5'
VERY_LIGHT = 'F4F6F9'
GRAY = '666666'
BORDER = 'C9D2DE'
WHITE = 'FFFFFF'
GREEN = '2E6B4E'
RED = '8C2F39'


def rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color)


def set_run_font(run, size=10.5, bold=False, color='000000', italic=False):
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = rgb(color)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in('w:tcMar')
    if tc_mar is None:
        tc_mar = OxmlElement('w:tcMar')
        tc_pr.append(tc_mar)
    for margin, value in [('top', top), ('start', start), ('bottom', bottom), ('end', end)]:
        node = tc_mar.find(qn(f'w:{margin}'))
        if node is None:
            node = OxmlElement(f'w:{margin}')
            tc_mar.append(node)
        node.set(qn('w:w'), str(value))
        node.set(qn('w:type'), 'dxa')


def shade_cell(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn('w:shd'))
    if shd is None:
        shd = OxmlElement('w:shd')
        tc_pr.append(shd)
    shd.set(qn('w:fill'), fill)


def set_table_borders(table, color=BORDER, size='6'):
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.find(qn('w:tblBorders'))
    if borders is None:
        borders = OxmlElement('w:tblBorders')
        tbl_pr.append(borders)
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        node = borders.find(qn(f'w:{edge}'))
        if node is None:
            node = OxmlElement(f'w:{edge}')
            borders.append(node)
        node.set(qn('w:val'), 'single')
        node.set(qn('w:sz'), size)
        node.set(qn('w:color'), color)


def set_table_geometry(table, widths):
    total = sum(widths)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn('w:tblW'))
    if tbl_w is None:
        tbl_w = OxmlElement('w:tblW')
        tbl_pr.append(tbl_w)
    tbl_w.set(qn('w:w'), str(total))
    tbl_w.set(qn('w:type'), 'dxa')
    tbl_ind = tbl_pr.find(qn('w:tblInd'))
    if tbl_ind is None:
        tbl_ind = OxmlElement('w:tblInd')
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn('w:w'), '120')
    tbl_ind.set(qn('w:type'), 'dxa')
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        col = OxmlElement('w:gridCol')
        col.set(qn('w:w'), str(width))
        grid.append(col)
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn('w:tcW'))
            if tc_w is None:
                tc_w = OxmlElement('w:tcW')
                tc_pr.append(tc_w)
            tc_w.set(qn('w:w'), str(width))
            tc_w.set(qn('w:type'), 'dxa')
            set_cell_margins(cell)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement('w:tblHeader')
    tbl_header.set(qn('w:val'), 'true')
    tr_pr.append(tbl_header)


def prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement('w:cantSplit')
    tr_pr.append(cant_split)


def add_table(doc, headers, rows, widths, numeric_cols=()):
    table = doc.add_table(rows=1, cols=len(headers))
    set_table_borders(table)
    for idx, header in enumerate(headers):
        cell = table.rows[0].cells[idx]
        shade_cell(cell, BLUE)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(header))
        set_run_font(r, size=8.8, bold=True, color=WHITE)
    repeat_header(table.rows[0])
    prevent_row_split(table.rows[0])
    for ridx, row in enumerate(rows):
        cells = table.add_row().cells
        prevent_row_split(table.rows[-1])
        if ridx % 2 == 1:
            for cell in cells:
                shade_cell(cell, 'F8FAFC')
        for idx, value in enumerate(row):
            p = cells[idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if idx in numeric_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.05
            r = p.add_run(str(value))
            set_run_font(r, size=8.5)
    set_table_geometry(table, widths)
    after = doc.add_paragraph()
    after.paragraph_format.space_after = Pt(2)
    return table


def set_keep(paragraph, keep_next=False):
    ppr = paragraph._p.get_or_add_pPr()
    keep = OxmlElement('w:keepLines')
    ppr.append(keep)
    if keep_next:
        kn = OxmlElement('w:keepNext')
        ppr.append(kn)


def add_body(doc, text, bold_lead=None, after=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.10
    if bold_lead and text.startswith(bold_lead):
        r1 = p.add_run(bold_lead)
        set_run_font(r1, bold=True, color=DARK)
        r2 = p.add_run(text[len(bold_lead):])
        set_run_font(r2)
    else:
        set_run_font(p.add_run(text))
    return p


def add_callout(doc, label, text, fill=VERY_LIGHT, color=DARK):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.12)
    p.paragraph_format.right_indent = Inches(0.12)
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.line_spacing = 1.12
    ppr = p._p.get_or_add_pPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:fill'), fill)
    ppr.append(shd)
    borders = OxmlElement('w:pBdr')
    left = OxmlElement('w:left')
    left.set(qn('w:val'), 'single')
    left.set(qn('w:sz'), '18')
    left.set(qn('w:color'), color)
    borders.append(left)
    ppr.append(borders)
    set_run_font(p.add_run(label + ' '), bold=True, color=color)
    set_run_font(p.add_run(text), color='222222')
    return p


def add_page_field(paragraph):
    run = paragraph.add_run()
    fld_char1 = OxmlElement('w:fldChar')
    fld_char1.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText')
    instr.set(qn('xml:space'), 'preserve')
    instr.text = ' PAGE '
    fld_char2 = OxmlElement('w:fldChar')
    fld_char2.set(qn('w:fldCharType'), 'end')
    run._r.append(fld_char1)
    run._r.append(instr)
    run._r.append(fld_char2)
    set_run_font(run, size=9, color=GRAY)


def pct_change(v39, v310):
    return (v310 / v39 - 1) * 100


def load_factors(path):
    return {row['factor_key']: row for row in csv.DictReader(path.open(encoding='utf-8'))}


def main():
    f39 = load_factors(ROOT / 'data/factors/ecoinvent_3_9_1_cutoff_ipcc2021_factor_registry.csv')
    f310 = load_factors(ROOT / 'data/factors/ecoinvent_3_10_cutoff_ipcc2021_factor_registry.csv')
    gpc = json.loads((ROOT / 'results/background_factor_sensitivity_gpc.json').read_text())
    uci = json.loads((ROOT / 'results/uci_background_factor_sensitivity.json').read_text())
    bg_audit = json.loads((ROOT / 'results/background_database_audit.json').read_text())
    user_audit = json.loads((ROOT / 'results/user_provided_database_audit.json').read_text())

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

    styles = doc.styles
    normal = styles['Normal']
    normal.font.name = 'Songti SC'
    normal._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10
    for name, size, color, before, after in [
        ('Heading 1', 16, BLUE, 16, 8),
        ('Heading 2', 13, BLUE, 12, 6),
        ('Heading 3', 12, DARK, 8, 4),
    ]:
        style = styles[name]
        style.font.name = 'Heiti SC'
        style._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = rgb(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    header.paragraph_format.space_after = Pt(0)
    set_run_font(header.add_run('Industrial Solid Waste LCI Agent | Stage Report'), size=8.5, color=GRAY)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_run_font(footer.add_run('2026-07-13  |  '), size=9, color=GRAY)
    add_page_field(footer)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(4)
    set_run_font(p.add_run('阶段技术报告'), size=10, bold=True, color=BLUE)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    set_run_font(p.add_run('背景数据库接入与下游应用验证'), size=23, bold=True, color='111111')
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(14)
    set_run_font(p.add_run('工业固废资源化前景 LCI Agent MVP · 2026年7月13日'), size=12.5, color=GRAY)
    for label, value in [
        ('项目目录', str(ROOT)),
        ('本次输入', 'ecoinvent 3.9.1、ecoinvent 3.10 累计 LCIA 工作簿；CML-IA August 2016'),
        ('计算方法', 'IPCC 2021 no LT / climate change / GWP100 no LT'),
        ('当前状态', '可运行、可复查；尚不是完整产品系统 LCA'),
    ]:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        set_run_font(p.add_run(label + '：'), size=9.5, bold=True, color=DARK)
        set_run_font(p.add_run(value), size=9.5)
    rule = doc.add_paragraph()
    rule.paragraph_format.space_before = Pt(8)
    rule.paragraph_format.space_after = Pt(8)
    ppr = rule._p.get_or_add_pPr()
    p_bdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '16')
    bottom.set(qn('w:color'), BLUE)
    p_bdr.append(bottom)
    ppr.append(p_bdr)

    add_callout(
        doc,
        '结论',
        '三个工作簿已经接入。两个 ecoinvent 文件可用于累计排放因子查找和版本敏感性，CML 文件可用于方法参考；三者都不能替代完整 LCI 数据库。当前已从两个 ecoinvent 版本各抽取 15 个 GWP100 因子，并完成两组下游路线排序验证。',
        fill='EAF1F8',
        color=BLUE,
    )

    doc.add_heading('1. 用户工作簿的准确分类', level=1)
    add_body(doc, '本次接入首先区分“累计 LCIA 结果”“LCIA 方法表”和“完整 LCI 数据库”。只有前两类数据被提供，因此当前计算采用因子注册表方式，不宣称能够遍历 ecoinvent 技术圈供应链。')
    files = user_audit['files']
    add_table(doc, ['文件', '规模', '当前用途', '不能完成的任务'], [
        ['ecoinvent 3.9.1 cut-off', '21,242 × 716', '版本敏感性；15个指定因子', '重建产品系统、供应链追踪'],
        ['ecoinvent 3.10 cut-off', '23,527 × 620', '主背景因子源；15个指定因子', '单元过程交换与完整 LCI'],
        ['CML-IA Aug 2016', '34个工作表', '表征因子、归一化和旧方法参考', '背景过程查找与技术圈计算'],
    ], [1900, 1400, 2800, 3260])
    add_body(doc, 'CML 原始 .xls 已转换为等内容 .xlsx 副本，便于 Python 读取；原始文件和转换文件的 SHA-256 均已写入审计记录。用户提供文件保留在本地数据目录，不应随公开代码仓库再分发。')

    doc.add_heading('2. 背景数据库与过程映射', level=1)
    add_body(doc, f"公开数据库索引现包含 {bg_audit['indexed_processes']:,} 个过程。USLCI 提供中国电力代理、燃料、运输和部分废物处理过程；NIST CONMAT 提供水泥、矿渣水泥、骨料和预拌混凝土；U.S. Electricity Baseline 的嵌套 meta.zip 已被解析。")
    add_table(doc, ['数据源', '过程数', '当前作用', '状态'], [
        ['USLCI 1.2026-06.0', '1,425', '中国电力代理、运输、骨料、部分废物处理', '已索引'],
        ['NIST CONMAT', '1,063', '水泥、矿渣水泥、骨料、预拌混凝土', '已索引'],
        ['U.S. Electricity Baseline', '771', '美国电网消费组合与区域电力', '已索引'],
        ['TRACI 2.2', '10类指标', '美国 LCIA 方法；需 FEDEFL 基础流', '已下载'],
    ], [2200, 1100, 4160, 1900], numeric_cols=(1, 3))
    add_callout(doc, '已修复', '美国电力映射不再误选刚果或中国的同名 Electricity; at grid 过程，现指向 Electricity; at grid; consumption mix - US - US（process ID: 9679bdee-45fe-3d5d-8d45-f69cdefbc5cc）。', fill='EDF7F1', color=GREEN)

    doc.add_heading('3. ecoinvent 因子注册表', level=1)
    add_body(doc, '抽取采用活动名称、地域和参考产品三项精确匹配。对于版本间地域标签变化，按预设优先级选择 RoW 或 GLO；同一优先地域若出现多个匹配，程序直接报错，不静默覆盖。')
    keys = [
        ('electricity_kgco2e_per_kwh', '中国中压电力', 'kg CO2e/kWh'),
        ('transport_kgco2e_per_tkm', '未指定货车运输', 'kg CO2e/tkm'),
        ('sodium_hydroxide_kgco2e_per_kg', 'NaOH（无水计）', 'kg CO2e/kg'),
        ('sodium_silicate_kgco2e_per_kg', '硅酸钠（无水计）', 'kg CO2e/kg'),
        ('portland_cement_kgco2e_per_kg', '波特兰水泥', 'kg CO2e/kg'),
        ('ggbfs_kgco2e_per_kg', '磨细高炉矿渣', 'kg CO2e/kg'),
        ('superplasticizer_kgco2e_per_kg', '混凝土塑化剂代理', 'kg CO2e/kg'),
        ('water_kgco2e_per_kg', '自来水', 'kg CO2e/kg'),
    ]
    factor_rows = []
    for key, label, unit in keys:
        v39 = float(f39[key]['value'])
        v310 = float(f310[key]['value'])
        factor_rows.append([label, f'{v39:.4g}', f'{v310:.4g}', f'{pct_change(v39, v310):+.1f}%', unit])
    add_table(doc, ['因子', 'v3.9.1', 'v3.10', '版本变化', '单位'], factor_rows, [2450, 1350, 1350, 1450, 2760], numeric_cols=(1, 2, 3))
    add_body(doc, '钢渣和铜渣条目必须保留 cut-off 与负参考产品量的解释。basic oxygen furnace slag for recovery 在 cut-off 入口可为零，但破碎、磨细、运输和后处理不能随之归零；copper slag market 的参考产品量为 −1 kg，不能直接当作普通正产品材料因子。')

    doc.add_heading('4. 下游应用验证', level=1)
    doc.add_heading('4.1 粉煤灰地聚物混凝土：绝对值变化但决策稳定', level=2)
    d310 = gpc['decision_summary_vs_source_paper']['ecoinvent_3_10_hybrid']
    d39 = gpc['decision_summary_vs_source_paper']['ecoinvent_3_9_1_hybrid']
    add_body(doc, f"在 12 个配方和 C40/C60/C70 三个强度等级内，替换骨料、NaOH、硅酸钠和运输因子后，v3.9.1 情景的 partial GWP 平均提高 {d39['mean_partial_gwp_change_pct']:.2f}%，v3.10 情景平均提高 {d310['mean_partial_gwp_change_pct']:.2f}%。")
    add_table(doc, ['强度等级', '论文因子最优', 'v3.9.1 最优', 'v3.10 最优', '最大热点'], [
        [grade,
         gpc['grade_results'][grade]['source_paper']['best_mix'],
         gpc['grade_results'][grade]['ecoinvent_3_9_1_hybrid']['best_mix'],
         gpc['grade_results'][grade]['ecoinvent_3_10_hybrid']['best_mix'],
         'sodium silicate']
        for grade in ['C40', 'C60', 'C70']
    ], [1500, 1800, 1800, 1800, 2460], numeric_cols=(0, 1, 2, 3))
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(3)
    p.add_run().add_picture(str(CHART), width=Inches(6.3))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    set_run_font(cap.add_run('图1｜背景因子替换改变 partial GWP 绝对值，但未改变各强度等级内的排序。'), size=8.5, color=GRAY, italic=True)
    add_callout(doc, '解释', '该案例证明背景因子替换链路可运行，也表明它目前只支持“结论稳健”而不是“发现非显然决策变化”。因此不能把这一个干净案例作为论文的主要应用验证。', fill='FFF6E6', color='8A5A00')

    doc.add_heading('4.2 UCI 固废混凝土：数据库版本改变近似候选排序', level=2)
    vc = uci['version_comparison']
    add_body(doc, f"在 1,030 条配方中，有 {uci['qualified_ge_40mpa_with_slag_or_fly_ash']} 条同时满足抗压强度不低于 40 MPa 且含矿渣或粉煤灰。仅计算原材料阶段时，两个 ecoinvent 版本没有改变全局最低 GWP 候选，但使 {vc['cases_with_rank_change']} 个配方发生名次变化，最大移动 {vc['maximum_rank_shift']} 位；前 20 名重合 {vc['top_20_overlap_count']} 个。")
    add_table(doc, ['强度带', '最优案例', '强度（MPa）', '固废胶凝占比', 'v3.10 原料GWP'], [
        [band,
         uci['scenarios']['ecoinvent_3_10']['best_by_strength_band'][band]['case_id'],
         f"{uci['scenarios']['ecoinvent_3_10']['best_by_strength_band'][band]['strength_mpa']:.1f}",
         f"{uci['scenarios']['ecoinvent_3_10']['best_by_strength_band'][band]['waste_binder_fraction']:.1%}",
         f"{uci['scenarios']['ecoinvent_3_10']['best_by_strength_band'][band]['raw_material_gwp_kgco2e_m3']:.1f} kg CO2e/m3"]
        for band in ['40-50 MPa', '50-60 MPa', '>=60 MPa']
    ], [1650, 1500, 1450, 1750, 3010], numeric_cols=(1, 2, 3, 4))
    add_body(doc, '这个结果更接近论文需要的下游验证：数据库版本差异主要影响中间和近似候选，而最优方案保持稳定。但 UCI 数据不报告运输、搅拌、养护、使用寿命和外加剂确切化学组成，因此它仍是性能约束与排序的验证夹具，不是完整 LCA 案例。')

    doc.add_heading('5. 当前可以使用的成果', level=1)
    add_table(doc, ['产物', '位置', '用途'], [
        ['背景过程索引', 'data/background_databases/background_process_index.csv', '3,259个过程的名称、ID、地域与版本'],
        ['背景映射', 'data/background_databases/background_mapping.csv', 'MVP流与公开过程候选映射'],
        ['ecoinvent 因子表', 'data/factors/ecoinvent_*_factor_registry.csv', '15个GWP100因子及来源、地域、参考量'],
        ['GPC 敏感性', 'results/background_factor_sensitivity_gpc.*', '绝对值、排序、热点与版本比较'],
        ['UCI 敏感性', 'results/uci_background_factor_sensitivity.*', '317个性能合格候选的版本排序变化'],
        ['数据审计', 'results/*database_audit.json', '分类、规模、哈希和使用边界'],
    ], [1850, 3880, 3630])

    doc.add_heading('6. 下一阶段实施顺序', level=1)
    add_body(doc, '下一阶段不需要立即补充 ecoinvent 完整数据库。现有文件足以继续完成“因子查找—前景清单—下游排序”的 MVP，但正式文章仍需要一个能够产生路线切换、热点迁移或边界条件 crossover 的真实案例。')
    add_table(doc, ['顺序', '工作项', '验收标准'], [
        ['1', '把 UCI 与公开文献案例统一到同一前景 LCI schema', '每个输入值有单位、来源、地域与分配标签'],
        ['2', '增加第二个真实工艺族：矿渣/钢渣/铜渣胶凝材料或混凝土', '至少两条性能可比、环境负荷接近的路线'],
        ['3', '对运输距离、活化剂用量、养护能耗和副产品分配做参数扫描', '出现可解释的排名交换或 crossover 区间'],
        ['4', '比较 direct LLM、schema LLM、守恒约束 workflow 与人工金标准', '抽取误差与人工修订量作为支撑指标'],
        ['5', '取得完整 .zolca 或授权 LCI 后再运行 openLCA/Brightway 产品系统', '验证累计因子筛查与完整 LCIA 的一致性'],
    ], [850, 3440, 5070], numeric_cols=(0,))
    add_callout(doc, '下一次真正需要用户输入的节点', '当第二工艺族的公开案例无法提供完整前景物料、能耗或性能数据时，需要用户确认候选论文或提供实验/项目台账；在此之前，代码、公开文献数据和现有工作簿仍可继续推进。', fill='EAF1F8', color=BLUE)

    doc.add_heading('附录 A. 复现命令', level=1)
    commands = [
        'PYTHONPATH=src python3 scripts/audit_background_databases.py',
        'PYTHONPATH=src python3 scripts/build_ecoinvent_factor_registry.py',
        'PYTHONPATH=src python3 scripts/audit_user_provided_background_tables.py',
        'PYTHONPATH=src python3 scripts/compare_background_factor_scenarios.py',
        'PYTHONPATH=src python3 scripts/compare_uci_background_factor_scenarios.py',
    ]
    for command in commands:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.18)
        p.paragraph_format.space_after = Pt(3)
        ppr = p._p.get_or_add_pPr()
        shd = OxmlElement('w:shd')
        shd.set(qn('w:fill'), 'F2F4F7')
        ppr.append(shd)
        r = p.add_run(command)
        r.font.name = 'Menlo'
        r._element.get_or_add_rPr().rFonts.set(qn('w:ascii'), 'Menlo')
        r._element.get_or_add_rPr().rFonts.set(qn('w:hAnsi'), 'Menlo')
        r.font.size = Pt(8.5)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(OUT)


if __name__ == '__main__':
    main()
