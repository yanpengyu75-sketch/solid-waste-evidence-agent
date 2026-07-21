from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from pathlib import Path
import json

root=Path(__file__).resolve().parents[1]
out=root/'reports/MVP阶段完成报告_20260712.docx'
doc=Document(); sec=doc.sections[0]; sec.top_margin=Inches(.7); sec.bottom_margin=Inches(.7); sec.left_margin=Inches(.8); sec.right_margin=Inches(.8)
styles=doc.styles; styles['Normal'].font.name='Songti SC'; styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'),'宋体'); styles['Normal'].font.size=Pt(10.5)
for sname,size,color in [('Heading 1',15,(31,78,121)),('Heading 2',12,(47,85,151))]:
 s=styles[sname]; s.font.name='Heiti SC'; s._element.rPr.rFonts.set(qn('w:eastAsia'),'黑体'); s.font.size=Pt(size); s.font.bold=True; s.font.color.rgb=RGBColor(*color)

def para(text,bold=False):
 p=doc.add_paragraph(); p.paragraph_format.line_spacing=1.18; p.paragraph_format.space_after=Pt(5); p.paragraph_format.first_line_indent=Inches(.25); r=p.add_run(text); r.bold=bold; return p

def table(headers,rows):
 t=doc.add_table(rows=1,cols=len(headers)); t.style='Table Grid'; t.alignment=WD_TABLE_ALIGNMENT.CENTER
 for i,h in enumerate(headers):
  c=t.rows[0].cells[i]; c.text=h; c.paragraphs[0].runs[0].bold=True
  for run in c.paragraphs[0].runs: run.font.color.rgb=RGBColor(255,255,255); run.font.size=Pt(9)
  tcPr=c._tc.get_or_add_tcPr(); from docx.oxml import OxmlElement; shd=OxmlElement('w:shd'); shd.set(qn('w:fill'),'2F5597'); tcPr.append(shd)
 for row in rows:
  cells=t.add_row().cells
  for i,v in enumerate(row): cells[i].text=str(v); cells[i].paragraphs[0].runs[0].font.size=Pt(9)
 return t

p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; r=p.add_run('工业固废资源化 LCI Agent MVP 阶段完成报告'); r.bold=True; r.font.size=Pt(20); r.font.color.rgb=RGBColor(31,78,121)
p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.add_run('2026年7月12日').font.size=Pt(11)
para('本报告记录当前代码、公开案例、模型调用和下游筛查的实际完成状态。所有筛查排放因子均明确标注为复现或测试用途，不作为论文新结果。')

doc.add_heading('一、当前已经完成的链路',1)
para('当前 MVP 已经打通：公开论文补充材料 → PDF 文本 → 结构化字段 → 证据位置 → 确定性标准化 → 质量/元素检查 → 前景流 → 筛查 LCA → 路线排序。')
table(['层级','当前实现','状态'],[
['模型调用','复用已登录 Codex App 的 Codex CLI；不要求 OPENAI_API_KEY 环境变量','已验证'],
['结构化抽取','JSON schema 约束、字段名、单位、证据片段','已验证'],
['守恒检查','湿基/干基、质量闭合、元素闭合、非法输入识别','已验证'],
['公开案例','粉煤灰地聚物 12 条、铜渣混凝土 16 条','已导入'],
['下游计算','透明部分 GWP、强度等级约束、GPC/OPC 对比','已运行'],
['失败处理','错误案例被拒绝并输出具体闭合误差','已验证']])

doc.add_heading('二、模型抽取测试',1)
table(['来源','行数','字段数','当前运行结果'],[
['Shi et al. 2021，粉煤灰地聚物 Supplementary Table S3','12','120','120/120 精确匹配'],
['De Pedro et al. 2023，铜渣混凝土 Table 3','16','112','112/112 精确匹配']])
para('这两个结果仅说明模型能够复制干净、格式明确的公开表格。它们还不能证明模型在复杂正文、图表、单位冲突、缺失值或跨来源案例上的泛化能力。')

doc.add_heading('三、当前筛查计算',1)
para('对 Shi et al. 的 12 个粉煤灰地聚物配方，系统依据论文中报告的原料因子、运输因子和高温养护值，计算 partial GWP。这个计算没有假装完整复现论文，而是把每个贡献拆开保存。')
table(['目标强度','当前 partial-GWP 最低配方','partial-GWP（kg CO2e/m3）'],[
['C40','Mix 1','248.35'],['C60','Mix 5','255.43'],['C70','Mix 9','257.06']])
para('系统还将同一论文中的 OPC 配方导入，形成 GPC 与 OPC 的初步比较。这个结果目前只能用于验证代码路径和下游排序，尚未满足正式 LCA 论文的背景数据库、分配和不确定性要求。')

doc.add_heading('四、项目文件',1)
for x in [
f'项目根目录：{root}',
'模型端到端结果：results/llm_demo_result.json',
'公开表格 benchmark：results/public_extraction_benchmark.json、results/copper_slag_extraction_benchmark.json',
'筛查 LCA：results/shi2021_gpc_screening_results.csv、results/gpc_opc_screening_comparison.json',
'图：results/shi2021_gpc_screening.png',
'运行说明：README.md',
'实验配置：configs/benchmark.yaml']:
 p=doc.add_paragraph(style='List Bullet'); p.paragraph_format.space_after=Pt(3); p.add_run(x)

doc.add_heading('五、目前还不能宣称的内容',1)
for x in ['不能宣称 Agent 已经跨文献泛化；目前只有两张干净表格。','不能宣称完整 LCA 已完成；当前为透明 partial-GWP 筛查。','不能宣称守恒约束解决产品性能；性能仍使用公开强度等级或 UCI 数据作为约束。','不能宣称模型优于人工；人工修订时间和盲法专家比较尚未开始。']:
 p=doc.add_paragraph(style='List Bullet'); p.paragraph_format.space_after=Pt(3); p.add_run(x)

doc.add_heading('六、下一阶段需要你的最小输入',1)
para('代码和公开案例现在可以继续扩展。真正需要你介入的第一个节点，是从候选公开案例中确认哪些字段在环境工程上必须作为“关键字段”进入金标准。建议你只需要确认三类问题：')
for x in ['第一篇文章是否继续限定为矿物固废建材/胶凝材料过程族；','功能单位是否采用 1 m3 合格混凝土或 1 t 合格胶凝材料；','你是否有 ecoinvent 或其他背景数据库许可；如果没有，我继续使用公开排放因子并明确标注。']:
 p=doc.add_paragraph(style='List Number'); p.paragraph_format.space_after=Pt(3); p.add_run(x)
para('在你确认之前，我仍可以继续完成第二轮公开文献收集、困难案例构造、人工修订计时模板、模型消融脚本和论文图表模板。')

doc.save(out); print(out)
