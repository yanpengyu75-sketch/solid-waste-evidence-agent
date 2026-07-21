# Industrial Solid Waste LCI Agent MVP

这是第一版可运行 MVP，目标是把“文献/文本中的工艺信息”转换成带证据和单位的前景 LCI，并通过确定性检查和下游环境决策验证其用途。

**Author:** Pengyu Yan<br>
**Affiliation:** Heilongjiang University of Science and Technology<br>
**Contact:** yanpengyu75@gmail.com<br>
**Repository:** https://github.com/yanpengyu75-sketch/solid-waste-evidence-agent<br>
**Target journal:** Environmental Science & Technology

## GitHub公开范围

GitHub仓库仅发布实现Agent所需的源代码、配置、测试、依赖文件和软件元数据。
论文正文、补充材料、实验结果、人工Reference、论文全文、解析后的全文语料和
ecoinvent等许可数据库均不上传到GitHub。

克隆source-only仓库后，可运行不依赖论文、结果或许可数据库的核心测试：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
make test-source-only PYTHON=.venv/bin/python
```

下方论文复现命令只适用于包含冻结输入和结果的本地完整研究工作区，不适用于
GitHub上的source-only代码仓库。

## 本地完整工作区的论文复现入口

当前论文版本研究的是跨工艺定量证据检索与“可计算复用”之间的差距，而不是
宣称自动完成任意固废工艺的LCA。提交级正文、图、补充材料、机器可读表和
冻结配置均由仓库脚本生成。

```bash
cd /path/to/solid_waste_lci_agent_mvp
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
make reproduce-paper PYTHON=.venv/bin/python
```

该入口不重新调用模型，也不下载论文；它从冻结运行产物重建论文图表、正文和
补充材料，并运行发布包测试。`Supplementary_Tables_v1.xlsx` 已随版本提供。
如果本地存在用于生成该工作簿的可选Node运行时，脚本会同时重建工作簿；
否则以CSV/JSON机器可读文件作为可复现主数据，并校验已提交工作簿仍存在。

代码按MIT许可证发布。论文PDF、ecoinvent及其他受许可限制的数据库不随源码
重新分发。

## Source-only public repository boundary

The GitHub repository is exported from a committed Git reference without the
internal Git history. It contains source code, configurations, tests and
package metadata only. Manuscripts, supplementary files, data manifests,
benchmark results, source-paper PDFs, parsed full text, ecoinvent files,
human working workbooks, chat/session artifacts and local QA previews are
deliberately excluded.

The release can be regenerated and audited with:

```bash
.venv/bin/python scripts/export_public_repository_v1.py \
  --source-ref HEAD \
  --output ../solid-waste-evidence-agent-public \
  --source-only \
  --force
```

The exporter fails closed on licensed-database paths, oversized files, local
absolute paths and common API-token patterns. In source-only mode it does not
create or publish a research-artifact manifest.

## 2026-07-20：20篇探索性Reference评价完成

33篇冻结论文上的Agent、Direct LLM和关键词规则执行结果保持不变。单专家
Reference工作簿现冻结其中20篇作为评价子集，另外13篇保持空白并列为reserve。
由于停止在20篇的决定发生在首批10篇诊断结果已经查看之后，该评价被明确标为
`post_checkpoint_exploratory_fixed_subset`，不能写成前瞻性功效设计，也不能
支持“Agent显著优于Direct LLM”或“适用于任意固废工艺”的结论。

冻结Reference当前20篇均具有明确的主数值判定。按冻结的1%相对容差：

- Agent：18/20，90.0%，95% Wilson CI 69.9%–97.2%；
- Direct LLM：17/20，85.0%，95% Wilson CI 64.0%–94.8%；
- 关键词规则：7/20，35.0%，95% Wilson CI 18.1%–56.7%。

Agent与Direct LLM只有3个不一致配对，双侧精确McNemar检验`p=1.0`，因此不能
声称两者存在确定的性能差异。Agent相对关键词规则有11个单向正确的不一致
配对，探索性双侧精确检验`p=0.0009765625`。

错误接受比例分别为Agent 2/20（10%）、Direct LLM 4/20（20%）和关键词规则
13/20（65%）。但是readiness评价只有7篇具有非“不确定”的人工状态；Agent的
确定性门控在这7篇中接受0篇，覆盖率为0。这说明当前系统虽然能够较准确地恢复
报告值并减少错误接受，但对“可直接复用建模”的判断过于保守，尚不能宣称已经
提供高覆盖的模型就绪数据。

当前论文状态为`exploratory_results_ready`：可以开始撰写方法、结果和限制，
但只能报告固定20篇子集上的描述性结果。Reference仍有5条质量提示，其中包括
一条占位式证据文本；正式投稿前需要清理，不能把当前子集称为无缺陷Gold。

关键产物：

```text
configs/evidence_readiness_reference_subset_v1.json
results/evidence_readiness_v3/reference_subset_decision_v1.json
results/evidence_readiness_v3/reference_subset_refreeze_audit.json
results/evidence_readiness_v3/single_expert_reference_audit.json
results/evidence_readiness_v3/exploratory_reference_statistics.json
results/evidence_readiness_v3/formal_reference_final_gate.json
results/evidence_readiness_v3/paper_claim_gate.json
```

下方较早日期的小节保留为项目历史记录；其中“Reference仍待完成”等状态已被
本节取代。

## 2026-07-16主论文重新定位

热化学冻结挑战已经完成：3篇未用于调参的论文共生成6条抽取记录，但只有1条
进入model-ready数据，另外2篇主动弃权、1篇需要复核。冻结执行本身有效，
但结果说明“不断增加任务schema，再验证一种新工艺”的路线不适合作为主论文。
它会持续要求新的任务语料和专用字段，也无法回答Agent在环境工程中的科学意义。

当前主论文改为研究**固废资源化文献的数据充分性与工程决策稳健性**。Agent
不再承诺重建每种工艺的完整模型，而是围绕论文中的定量主张，判断其是否具有
明确结果、单位与基准、条件、比较对象和可追溯证据；在信息充足时复现报告
结果，并检验路线排序或环境结论是否会因电力、运输、试剂、分配和功能基准
变化而反转。

这使不同工艺共享同一个“定量主张—证据—可重建性—决策稳健性”评价对象，
而不是共享一套不现实的工艺字段。广泛语料用于回答环境工程问题：多少研究
真正可以被计算复用、最常缺少什么、哪些结论稳健。Agent只是完成大规模审计
的工具。人工步骤缩减为最后对分层抽样子集核验可重建性、关键数值和证据位置，
不再为每个工艺建立完整Gold。

当前冻结设计与通用证据合同：

```text
configs/evidence_readiness_robustness_study_v3.json
configs/evidence_readiness_contract_v1.json
configs/non_predictive_validation_protocol_v1.json
docs/evidence_readiness_robustness_redesign_v3.md
docs/non_predictive_validation_protocol_v1.md
```

原有胶凝材料负学习曲线和热化学冻结挑战均保留为负面开发证据，不删除、不
包装为成功泛化。通用定量主张抽取和确定性readiness gate已经实现，不再继续
增加新的工艺专用主流程。

开发入口：

```bash
PYTHONPATH=src .venv/bin/python scripts/run_claim_readiness_agent.py \
  --input PAPER.pdf \
  --output-dir results/claim_readiness_development_v1/PAPER_ID
```

当前三篇开发论文在通用修复后共抽取15个主张，其中12个的主结果原句通过
自动回源；12个被判定为`reported_but_not_reconstructible`，3个为
`not_quantitatively_assessable`，没有任何主张被提升为可重建或决策就绪。
三个冻结开发锚点中，2个恢复了正确的结果类型、数值和证据，1个未被优先
抽取；只有1个同时满足当前严格的单位/基准可比规则。这些结果只用于开发诊断，
不构成未见论文准确率或跨工艺泛化证据。修复前输出保存在
`results/claim_readiness_development_v1_pre_generic_fix/`，修复后审计在
`results/claim_readiness_development_v1/development_audit.json`。

复现开发审计：

```bash
PYTHONPATH=src .venv/bin/python \
  scripts/audit_claim_readiness_development.py
```

主论文不再强制建立跨工艺预测模型。Agent验证采用四层组合：冻结的论文报告
结果复现、可自动判定的证据扰动测试、带错误惩罚的风险—覆盖评价，以及流程
冻结后的分层单专家盲审。预测模型只在以后出现自然统一且样本充分的子领域时
作为可选附加实验。

第一轮冻结外部锚点挑战使用了4篇在核心代码冻结后才检索和下载的Nature
Portfolio论文，覆盖聚酰胺、聚酯、废锂电池和聚乙烯回收。冻结执行有效：
20个抽取主张中18个主结果原句自动回源，1个进入`reconstructible`。但是4个
预冻结单一锚点中只有1个恢复了相同的结果类型、数值和证据，严格单位/基准
评分没有通过项。该结果不能解释为25%总体准确率，因为“每篇只选一个锚点”
与“Agent自行选择最多5个主要主张”之间存在目标选择歧义；例如Agent抽取了
同一论文中更主要的回收结果，却没有抽取预先选定的次级数值。该挑战因此保留
为冻结的外部设计诊断，不用于调高结果，也不宣称正式性能。下一版将把用户的
定量问题显式传给同一个通用主张合同，以消除“主要主张”选择的任意性，而不是
增加工艺专用字段。

外部挑战配置和审计：

```text
configs/evidence_readiness_external_challenge_v1.json
data/corpus/formal_anchors/evidence_readiness_external_challenge_v1/freeze_audit.json
results/claim_readiness_external_challenge_v1/external_challenge_audit.json
```

随后在同一批已见论文上进行了查询条件适配。统一问题被传入页面选择和主张
抽取，`conversion + selectivity`、`yield + purity`以及不同产品结果不再被
错误合并为重复实验；错误页码只有在原句能唯一匹配到另一页时才会被确定性
纠正，多页重复仍保持未验证。四篇论文的最终适配运行生成31个主张，其中24个
主结果原句通过回源，4个冻结锚点中2个恢复了正确的结果类型、数值和证据；
严格单位与基准评分仍无通过项，也没有主张进入决策稳健性测试。

这些结果仍不是正式性能。四篇论文已经用于修改提示词、结果边界和证据定位，
且不同重跑之间存在明显输出波动。适配审计因此明确记录
`used_for_tuning=true`、`eligible_for_formal_evaluation=false`。它支持两项
工程判断：通用问题可以减少跨指标合并错误，但一个宽泛问题仍不能唯一指定
论文中应恢复的目标。下一轮冻结挑战必须在运行前同时固定论文、逐篇科学问题、
目标锚点、全文hash和核心代码；Agent运行时仍只能读取问题和论文，不能读取
锚点、补充材料或人工答案。

查询适配配置和审计：

```text
configs/evidence_readiness_query_adaptation_v1.json
results/claim_readiness_query_adaptation_v1/query_adaptation_audit.json
```

第二轮外部挑战随后按前瞻顺序执行。核心代码固定在`32c4e69`；之后才检索
并下载6篇未出现在基线仓库中的Nature Portfolio论文。论文、全文hash、逐篇
科学问题、答案锚点和评价代码均在Agent运行前冻结。6篇覆盖电子废物金回收、
废电池膜分离、微波塑料转化、平方米尺度光重整、混纺纺织品回收和焚烧飞灰
解毒，预冻结目标包括scalar、range、curve和optimum四种结果类型。

冻结执行有效。Agent对6个窄问题各返回1个目标主张，6个原句全部自动回源；
5个恢复了与冻结锚点相同的结果类型和数值结构。6个主张均被判为
`reported_but_not_reconstructible`，没有进入独立重建或决策稳健性测试。
主要阻断项是重建输入不完整、缺少可执行的重建引用、基准缺失和论文内部条件
冲突。这一结果说明“找到并引用报告值”与“获得可计算复用的数据”是两个不同
问题。

未将5/6写成准确率。唯一未匹配项暴露的是基准设计缺陷：金回收问题询问论文
报告的“最大容量”，冻结锚点选取摘要中的2829.7 mg g−1，而正文还报告了
60 °C下6368.4 mg g−1的更高Qm，Agent返回后者且原句有效。因此保留原始冻结
分数，不事后改答案，也不把该项算作模型数值错误。下一批基准必须在运行前
增加问题—锚点唯一性检查。严格单位和basis字符串相等为0/6，只保留为过严
诊断，不作为正确率。

第二轮配置、冻结审计和结果：

```text
configs/evidence_readiness_external_challenge_v2_protocol.json
configs/evidence_readiness_external_challenge_v2.json
data/corpus/formal_anchors/evidence_readiness_external_challenge_v2/freeze_audit.json
results/claim_readiness_external_challenge_v2/external_challenge_audit.json
results/claim_readiness_external_challenge_v2/post_run_design_review.json
results/claim_readiness_external_challenge_v2/question_anchor_uniqueness_diagnostic.json
```

已新增保守的“问题—锚点唯一性”预筛器。它扫描与问题关键词相连的全文句子，
列出同单位候选值，但不自动裁决科学答案。对v2进行事后诊断时，6项全部需要
人工确认；其中金回收项明确检出了2829.7和6368.4 mg g−1等多个候选，从而
复现了运行后发现的基准歧义。该诊断不改变v2原始分数。未来冻结挑战必须在
Agent运行前执行同一检查，所有被标记项需先改写问题或确认唯一锚点。

```bash
PYTHONPATH=src .venv/bin/python \
  scripts/audit_question_anchor_uniqueness.py
```

主论文现使用单独的readiness审计，不再沿用旧版“混凝土预测+字段Gold”为
必需条件的检查表。当前机器状态是`automation_in_progress`：通用主张合同、
确定性readiness gate、冻结查询挑战和唯一性预筛器已经存在；正式跨工艺语料、
真实重建结果、决策稳健性结果及最后的单专家盲审仍未完成。抗压强度预测模型、
跨工艺统一预测模型和人工效率实验均不是主论文必需项。

```bash
PYTHONPATH=src .venv/bin/python \
  scripts/audit_evidence_study_readiness.py
```

报告结果的重建层已经实现为独立的确定性工具。它只读取hash冻结的CSV或JSON
源数据，可从源行重建scalar、range、replicates和curve，也可从分数重新计算
ranking，或从实验点重新定位optimum。它不会把Agent输出JSON重新排版后称为
“复现”；源文件hash不符、曲线横坐标重复或最优点并列时会失败或转入
`needs_review`。

```bash
PYTHONPATH=src .venv/bin/python \
  scripts/reconstruct_reported_result.py \
  --spec RECONSTRUCTION_SPEC.json \
  --output results/evidence_readiness_v3/RECONSTRUCTION.json
```

决策稳健性层也已实现为通用线性压力测试器。输入是hash冻结的路线系数表和
预注册的stressor上下界，而不是某一种固废工艺的固定字段。程序计算基线排序、
所有边界组合下的排序保持率、结论反转次数、并列/不确定场景，以及单因素变化
时能够触发反转的脆弱性来源。基线并列、系数缺失或源文件hash变化时不会给出
强行结论。

```bash
PYTHONPATH=src .venv/bin/python \
  scripts/run_decision_robustness.py \
  --spec DECISION_SPEC.json \
  --output results/evidence_readiness_v3/DECISION.json
```

新版验证器按同一批`paper_claim_pair`比较`direct_llm`、规则基线和完整Agent，
计算不安全接受率、已接受主张精度、覆盖率、risk–coverage曲线、证据位置正确率
以及多个预注册错误惩罚下的效用。不同方法的item集合不一致时结果会转为
`needs_review`，防止用不同难度样本做不公平比较。该评估器已经完成，但正式
指标仍需等待最后独立Reference，当前没有生成任何伪准确率。

```bash
PYTHONPATH=src .venv/bin/python \
  scripts/evaluate_selective_validation.py \
  --input PAIRED_REFERENCE_ROWS.csv \
  --evaluation-id evidence_readiness_v3 \
  --output results/evidence_readiness_v3/baseline_audit.json
```

跨工艺元数据候选池已从OpenAlex建立：6个过程族各50篇，共300篇，DOI无重复；
2020–2026年均有覆盖。当前文件明确标记为
`metadata_candidate_pool_not_formal_inclusion`，297篇只是机器题名初筛候选，
3篇为`needs_review`。其中14篇DOI已存在于仓库历史，已单独标记，未来不得
进入unseen子集。这些状态不能直接当作正式纳入、人工Gold或Agent性能。
下一步仍需按冻结协议获取全文、验证是否为原始定量实验，并据实际纳入率论证
正式样本量。

```text
configs/evidence_readiness_cross_process_discovery_v1.json
data/corpus/discovery/evidence_readiness_v3/candidate_manifest.csv
results/evidence_readiness_v3/discovery_audit.json
```

```bash
PYTHONPATH=src .venv/bin/python \
  scripts/discover_evidence_readiness_corpus.py
```

随后冻结了18篇开放全文检索试点，每个过程族3篇，全部排除仓库历史DOI并标记
为`retrieval_pilot_development`。自动恢复得到11个经过`%PDF`、文件大小和
SHA-256验证的PDF，11个均可提取正文；另外7个为`retrieval_exhausted`。
试点自动可得率为11/18（61.1%），Wilson 95%区间约为38.6%–79.7%。该区间
只用于规划后续检索量，不是正式样本量论证。下载失败仍不等于付费、非开放或
全文不存在，且这18篇均不能进入未来unseen评价。

```text
configs/evidence_readiness_retrieval_pilot_v1.json
data/corpus/discovery/evidence_readiness_v3/retrieval_pilot_queue.csv
data/corpus/discovery/evidence_readiness_v3/retrieval_pilot_download_manifest.csv
results/evidence_readiness_v3/retrieval_pilot_freeze_audit.json
results/evidence_readiness_v3/retrieval_pilot_download_audit.json
results/evidence_readiness_v3/retrieval_pilot_parse_audit.json
```

对检索试点中的4篇Nature Portfolio全文继续自动检查了Publisher Source
Data：2篇提供可下载数据，共验证14个XLSX文件；另2篇页面没有Source Data
链接。利用其中一篇电池—聚酯协同回收论文的Figure 5d原始工作簿，重建层直接
从hash冻结XLSX恢复了9点“处理规模—BHET最低售价”曲线，并在离散报告点中
重新定位到1500 K ton year−1的最低MSP条件。这里不是把Agent JSON重新排版：
数值来自Publisher Source Data，程序重新排序并求最优点。

这两个结果仍严格标记为`retrieval_pilot_development`，只证明真实Source
Data能够驱动通用重建代码，不是正式unseen性能，也尚未证明Agent能从论文
自动提出同一问题或恢复同一曲线。

```text
data/corpus/discovery/evidence_readiness_v3/retrieval_pilot_source_data_manifest.csv
configs/reconstruction_development/photothermal_bhet_msp_curve_v1.json
configs/reconstruction_development/photothermal_bhet_msp_optimum_v1.json
results/evidence_readiness_v3/reconstruction_development/development_audit.json
```

样本量敏感性规划比较了±5、±7.5、±8和±10个百分点四种精度。项目随后冻结
了±8个百分点方案：Stage 1目标为101篇可验证全文，首轮分层检索166篇。
166篇按六个过程族分配为28、28、28、28、27和27篇；同时在查看检索结果前
冻结94篇顺序固定的补充队列。只有首轮没有达到101篇时，才能按`reserve_rank`
继续检索，不能依据成功率或论文内容临时挑选更容易下载的论文。

冻结时排除了14篇仓库历史论文、18篇检索开发试点、3篇题名机器初筛
`needs_review`论文和5篇OpenAlex标为closed的论文。正式队列与开发试点在
paper_id和DOI上均无交集。这里冻结的是检索框架，不是正式纳入结论；全文仍需
通过PDF字节、大小、hash、解析和前瞻性问题锚点检查。专家Reference子集继续
留到自动阶段结束后单独论证。

正式检索随后严格按冻结顺序执行。首轮166篇得到94篇验证PDF，未达到101篇
目标；程序继续按预先冻结的补充队列顺序尝试23篇，在第23篇达到累计101篇后
立即停止，剩余71篇没有尝试。最终共尝试189篇，101篇均通过`%PDF`、文件大小、
SHA-256和文本解析检查，解析失败为0。六个过程族均保留在验证全文中，但不同
过程族的自动检索率明显不同；这属于检索可得性结果，不能解释为论文质量、
付费状态或Agent性能。

随后对101篇验证全文执行了前瞻性科学问题构造和数值锚点唯一性预检。问题包
在正式Agent运行前生成并冻结，每篇最多保留一个scalar或range问题。101篇中
33篇通过机器唯一性门槛，覆盖全部六个过程族；其余论文因无合格单句结果、
存在多个或不匹配数值候选、缺少同语义单位候选、需要复核或技术失败而未进入
正式Agent输入。这里的33个数值锚点是`machine_provisional_not_gold`，只证明
冻结规则下存在一个机器可识别候选，不构成正确答案或准确率。

正式Agent输入清单只包含全文路径及hash、科学问题和`max_claims`，不包含答案、
问题包路径、参考数值或锚点路径。执行代码冻结后，33篇均在未修改Agent核心的
条件下完成运行：25篇`completed`、7篇`needs_review`、1篇`abstained`，无
技术异常，共得到37条原句自动回源的定量主张。确定性readiness gate没有将
任何主张提升为`reconstructible`或`decision_stress_test_ready`，因此正式
重建和决策压力测试记录为“无合格主张”的零结果，而不是伪造下游分析。

机器临时锚点诊断中，32/33篇找到候选，29篇恢复了相同的数值结构、结果类型
且证据通过自动回源；但严格的完整锚点评分为0。该诊断不能写成正式准确率，
因为临时锚点不是独立专家Gold。当前自动阶段已经完成，readiness状态为
`ready_for_final_human_reference`；下一步只剩最后的单专家盲化Reference及
基于该Reference的正式选择性风险和准确性统计。

在产生任何人工Reference之前，已对同一33篇冻结输入完成两个配对基线。
`direct_llm`只接收同一科学问题和同一查询条件化正文，不使用完整主张schema、
证据门控或readiness gate；32篇直接作答、1篇弃权。`keyword_rule`只按问题
词项和数值句检索，33篇全部返回候选。两个基线均未读取Agent输出、问题包、
机器临时锚点或人工答案，执行代码和结果已单独冻结。当前只能报告运行覆盖与
原句回源情况，不能在Reference完成前报告正确率。

盲化单专家工作包也已经生成。工作包包含33篇论文的PDF路径和冻结科学问题，
但不包含Agent答案、基线答案、运行状态或机器临时锚点。专家只需为每篇回答
一个问题，并记录数值、单位、basis、原句、页码及可重建性，不需要标注完整
工艺字段。模板与工作副本初始hash一致，评价脚本会在33行全部完成前保持
`blocked_incomplete_reference`。

```text
results/evidence_readiness_v3/sample_size_sensitivity.json
results/evidence_readiness_v3/sample_size_justification.json
results/evidence_readiness_v3/formal_freeze_audit.json
results/evidence_readiness_v3/formal_download_audit.json
results/evidence_readiness_v3/formal_topup_audit.json
results/evidence_readiness_v3/formal_retrieval_audit.json
data/corpus/evidence_readiness_v3/formal_manifest.csv
data/corpus/evidence_readiness_v3/formal_retrieval_reserve.csv
data/corpus/evidence_readiness_v3/formal_download_manifest.csv
data/corpus/evidence_readiness_v3/formal_topup_manifest.csv
data/corpus/evidence_readiness_v3/formal_verified_manifest.csv
results/evidence_readiness_v3/formal_question_uniqueness_precheck.json
data/corpus/evidence_readiness_v3/formal_agent_input_manifest.csv
results/evidence_readiness_v3/formal_agent_input_freeze_audit.json
results/evidence_readiness_v3/formal_agent_execution_code_freeze_audit.json
results/evidence_readiness_v3/formal_agent_batch_run_audit.json
results/evidence_readiness_v3/formal_execution_audit.json
results/evidence_readiness_v3/formal_baseline_execution_code_freeze_audit.json
results/evidence_readiness_v3/formal_baseline_batch_run_audit.json
results/evidence_readiness_v3/formal_baseline_execution_audit.json
data/corpus/evidence_readiness_v3/formal_single_expert_reference_packet.json
results/evidence_readiness_v3/formal_single_expert_reference_packet_audit.json
outputs/formal_reference_v1/formal_single_expert_reference_working_v1.xlsx
results/evidence_readiness_v3/reconstruction_audit.json
results/evidence_readiness_v3/decision_robustness_audit.json
results/evidence_readiness_v3/prepublication_readiness_audit.json
```

## 2026-07-15研究主线调整

当前软件继续保留，但主论文不再以“为每一种固废工艺建立固定字段Gold并验证
通用抽取”为目标。该路线会随着工艺和科学问题变化持续新增schema与人工标注，
且现有胶凝材料机器语料没有表现出稳定的跨论文预测增益。

新的主问题是：给定一个科学目标、目标单位和待建立的模型，Agent能否从异质
固废文献中生成带原文证据的最小数据表和可执行模型，复现论文已报告结果，并
在论文级留出测试中保持预测或工程决策。正式验证以报告结果复现、下游模型、
风险—覆盖和未见任务迁移为主，不再要求为每个工艺族建立穷尽的字段级Gold。

冻结设计见：

```text
configs/open_world_model_construction_study_v2.json
docs/open_world_model_construction_redesign_v2.md
```

胶凝材料411篇候选、50篇model-ready论文及其负学习曲线继续保留，但只作为
开发证据和一个下游案例，不再定义通用Agent。下一步先实现声明式任务规格和
任务编译器，再选择两个开发任务及一个不修改通用代码的非胶凝材料留出任务。
在此之前不继续机械扩充混凝土语料，也不要求用户完成整套字段Gold。

声明式任务规格和第一版确定性任务编译器现已加入。任务文件只声明科学问题、
目标、单位、模型类型和领域术语，不绑定工艺专用Python插件。编译器根据开发
文本生成最小必填字段、语料中实际出现的可选字段、论文级划分规则、证据要求
及可冻结hash。三个以上开发文本只能使任务进入`pilot_ready`，正式冻结仍保持
`blocked_pending_corpus_audit`；没有开发语料时返回`needs_review`。这些状态
不会把任意少量开发文献自动升级为正式schema。

示例：

```bash
PYTHONPATH=src .venv/bin/python scripts/compile_task_spec.py \
  --task configs/task_specs/metal_recovery_yield_v1.json \
  --corpus PATH_TO_DEVELOPMENT_TEXT_DIRECTORY \
  --output results/task_compiler/metal_recovery_yield_v1.json
```

当前示例任务包括金属回收率和热化学产率。新增未知目标时可直接写新的JSON
任务规格；只要通用任务编译器不改代码，就不会被计为新增工艺Adapter。

任务规格冻结后，可直接对论文运行开放任务Agent：

```bash
PYTHONPATH=src .venv/bin/python scripts/run_task_conditioned_agent.py \
  --input PAPER.pdf \
  --task configs/task_specs/metal_recovery_yield_v1.json \
  --compiled-task PATH_TO_HASH_FROZEN_COMPILED_TASK.json \
  --output-dir results/task_runs/PAPER_ID
```

输出包括`task_spec.json`、`compiled_task.json`、`task_extraction.json`、
`model_ready_rows.json`和`task_run_result.json`。模型只能使用任务编译器允许
的字段；原句无法在PDF中回源，或者缺少材料角色、工艺路线和目标值时，该记录
不会进入model-ready数据。

开发阶段可以使用`--induce-fields-with-model`让模型提出跨多篇开发论文重复
出现的预测变量。每个新字段必须提供至少两篇开发文献中的原句，代码逐条回源
后才进入pilot schema。正式运行使用`--compiled-task`加载已冻结JSON，评价论文
不能再改变字段或schema hash。

热化学产率第一批开发pilot已登记并下载3篇开放PDF，全部通过`%PDF`、文件大小、
页数和SHA-256核验。它们固定为`task_schema_development`、
`used_for_tuning=true`、`eligible_for_formal_evaluation=false`，以后不能包装为
未见测试。模型按论文分别提出候选变量，代码要求至少两篇论文的原句均可回源；
当前接受了`heating_rate`，并保留`K/s`与`°C/min`两种原始单位，其他仅单篇
支持、语义重复或原句不可核验的变量均被拒绝。逐论文原始模型响应保存在
hash校验的`compiled_task_pilot_llm.claims/`中，供应端临时失败后可续跑，不会
重复调用已经成功的论文。

冻结该pilot schema后，3篇开发论文均通过同一任务Agent运行：共抽取15条记录，
其中12条通过必填字段、单位和原句核验进入model-ready数据；1篇运行状态为
`completed`，2篇为`needs_review`。这些数字只说明开发工作流已可执行并暴露了
缺值、原句和数值类型失败，不是正式准确率或未见泛化证据。机器审计见
`development_run_audit.json`，正式冻结仍为
`blocked_pending_corpus_audit`。早期Codex CLI超时/502失败文件继续保留为供应端
失败历史，不以手工字段替换模型结果。

任务冻结前先做元数据可得性审计：

```bash
make audit-task-metal PYTHON=.venv/bin/python
make audit-task-thermal PYTHON=.venv/bin/python
```

审计只生成OpenAlex候选、开放PDF元数据和任务信号统计。所有记录固定为
`formal_inclusion_status=not_assessed`、`read_status=not_read`；即使候选很多，
也不会自动允许冻结任务。必须后续确认重复目标、可用协变量、补充数据及论文级
建模可行性。

2026-07-15首轮元数据审计使用OpenAlex，并在限流时回退Crossref。收紧“目标+
热化学工艺+固废”联合条件后，热化学产率任务得到136条去重元数据、14条高优先
候选；金属回收率任务得到131条去重元数据、2条高优先候选。当前高优先项没有
可直接信任的PDF元数据链接。由于全文、重复数值目标和协变量尚未
核验，两项任务均保持`formal_task_freeze_allowed=false`。当前只把热化学产率
排在第一轮全文可得性pilot之前，不把它描述为已经选定的正式未见任务。

## 对话式界面

本地网页对话框支持上传 PDF/TXT、后台运行 Agent、查看过程图、缺失项、证据
核验和 LCA 状态，并可下载 `extraction.json`、`passport.json`、
`downstream.json` 与 `run_result.json`。分析完成后还可以继续针对论文提问，
回答会返回页码和原句，并在本地再次核验引用。

在 Mac 上可直接双击项目根目录中的 `start_chat.command`。终端窗口保持打开
期间，对话框会自动在浏览器中打开。

也可以从终端启动：

```bash
cd /path/to/solid_waste_lci_agent_mvp
PYTHONPATH=.:src .venv/bin/python app/chat_server.py
```

默认会打开：

```text
http://127.0.0.1:8765
```

也可以运行：

```bash
make chat PYTHON=.venv/bin/python
```

会话上传文件和运行产物保存在 `results/chat_sessions/`，该目录已排除在 Git
之外。界面完全在本机运行；模型调用继续使用 Codex App 已登录的认证状态或
环境变量中的 OpenAI API 配置。

## 固定论文决策基准

固定基准不只评价字段抽取，还评价抽取结果能否保持路线排序、环境热点和最终
工程选择。当前 v1 冻结了三个回顾性开发案例，并登记了四篇待独立标注的
Nature Communications 异质工艺论文。

```bash
make benchmark-fixed PYTHON=.venv/bin/python
```

详细实验约束见 `docs/fixed_paper_benchmark_v1.md`。当前 Agent 在铜渣混凝土
和废物陶瓷膜案例上完成了端到端决策链，但对粉煤灰地聚物混凝土表格在工艺
分类阶段 `abstained`；该失败被保留在基准结果中，不作事后删除。

## 约300条候选池到预测模型研究

主论文实验已改为一个有界子领域中的“文献数值抽取—结构化语料—真实预测
模型”验证。第一版聚焦固废衍生胶凝材料/混凝土，以 28 d 抗压强度为主要
预测目标；LCA/GWP 只作为满足强度约束后的附加应用。300是检索候选池规模，
不是必须正式纳入300篇。正式语料与Gold的最低样本量尚待根据协议筛选产出、
论文分组学习曲线/功效和指标置信区间冻结。

方法学冻结文件：

```text
docs/evidence_based_study_design_v1.md
```

语料配置和清单：

```text
configs/literature_to_model_study_v1.json
configs/sample_size_planning_v1.json
data/corpus/development_seed_manifest.csv
data/corpus/corpus_manifest_template.csv
```

运行机器可核验的清单、数据泄漏和 Gold 重叠抽样检查：

```bash
make validate-corpus PYTHON=.venv/bin/python
make plan-sample-sizes PYTHON=.venv/bin/python
```

当前正式语料量和Gold量仍待论证。样本量工具只生成Gold精度、字段聚类及
筛选产率情景，不会把300条候选池自动升级为正式样本量。正式清单将按论文和
作者团队分组，禁止把同一论文的不同配方随机分到训练集与测试集。

另有6篇Nature Communications论文按期刊、发表日期和工艺族元数据冻结为
RQ1候选评估集。它们与历史通用案例、20篇筛选验证集和17篇胶凝材料开发集
按DOI、PDF hash和路径均无交集。允许先运行Agent，之后再由不查看模型输出
的领域人员建立Gold；人工评分前不得用于调通用core或支持泛化结论。

```bash
make run-formal-generic PYTHON=.venv/bin/python
make build-generic-gold PYTHON=.venv/bin/python
```

第二条命令生成不含任何模型预测的长表Gold模板。当前模板预留240个字段槽，
人工步骤可以最后完成；模型运行结果与Gold在文件冻结前保持隔离。

抗压强度预测是第一篇论文的下游验证任务，不是通用 Agent 的适用范围定义。
项目已冻结为两条独立轨道：

- 通用轨道：跨工艺固废论文的证据、单位、缺失、冲突、过程图与拒答；
- 下游轨道：胶凝材料专用字段和 28 d 抗压强度预测。

下游模型误差不得直接用于修改通用 schema、router 或 prompt；混凝土专用
字段不得成为所有固废论文的必填字段。运行机器检查：

```bash
make validate-tracks PYTHON=.venv/bin/python
```

方法配置进一步把四类研究问题分开：跨工艺抽取只检验结构化抽取迁移；通用
模块消融只检验组件贡献；抗压强度模型只检验胶凝材料下游效用；多种预测算法
只检验该领域内对算法选择的稳健性。除非另一个非胶凝材料下游任务完成独立的
语料可得性、字段/目标定义、论文级划分和功效或学习稳定性评估并正式冻结，
项目不得声称跨任务数据效用。第二下游任务当前仅登记为
`candidate_not_frozen`，尚未选定为正式实验。

胶凝材料下游抽取已实现独立的`cementitious_materials_v1`适配器，不修改
通用Agent核心。20篇screening-validation论文被机器约束为“仅评价全文筛选”
的排他角色；另有17篇PDF预先登记为adapter development，二者按paper ID、
DOI、SHA-256和解析后路径均无交集。

单篇运行：

```bash
PYTHONPATH=src .venv/bin/python scripts/run_cementitious_extraction.py \
  --input PAPER.pdf \
  --output-dir results/cementitious_runs/PAPER/full_agent \
  --method full_agent
```

三条固定比较路径为`direct_llm`、`schema_only_llm`和`full_agent`。
`full_agent`逐字段核验PDF原句、单位和基准，只编译明确报告的28 d数据；
4 weeks可确定性换算为28 days，其他龄期不得插值冒充28 d。Gold路径及指向
Gold目录的符号链接会被runtime拒绝。

当前三个真实development run为1次`needs_review`和2次`abstained`，合计
22条抽取记录、4条编译行、0条model-ready。它们只暴露证据回指、28 d龄期
和配合比完整性失败，不是抽取成功率，也不支持RQ1或RQ3。详见
`docs/cementitious_extraction_prediction_protocol_v1.md`。

17篇已登记开发论文可用可恢复的批处理入口运行三种抽取条件：

```bash
make cementitious-development-batch PYTHON=.venv/bin/python
```

批处理只准备adapter开发输出。它不会读取筛选验证论文或Gold，也不会把开发
运行计入正式抽取准确率和下游预测结论。

当前通用清单中的 7 篇跨工艺论文均属于历史开发、适配或已运行挑战。其中两
篇曾被冻结为挑战论文，但现在已经被项目查看和运行，因此只保留为
`frozen_historical_challenge` 回归项，不属于正式 unseen 测试。通过这些
回归项只能说明旧功能没有退化，不能证明通用性或未见泛化已经成立。

从 OpenAlex 公开元数据建立候选池，并分别生成开放 PDF 队列和需要人工获取
全文的队列：

```bash
make discover-corpus PYTHON=.venv/bin/python
```

输出位于：

```text
data/corpus/discovery/cementitious_v1/candidate_metadata.csv
data/corpus/discovery/cementitious_v1/open_pdf_queue.csv
data/corpus/discovery/cementitious_v1/manual_fulltext_queue.csv
data/corpus/discovery/cementitious_v1/search_audit.json
```

`manual_fulltext_queue.csv` 表示公开元数据中没有发现可直接下载的 PDF，不
等同于已经证明论文一定付费；该表作为需要用户协助下载的持续记录。
`open_pdf_download_failures.csv` 另行记录 OpenAlex 虽提供开放 PDF 地址但
自动下载失败的论文；两类条目都保持 `not_read`，在真正拿到并核验全文前
不会被描述为已经阅读。下载失败状态与开放状态分开记录：
`oa_metadata_claim=open` 只表示 OpenAlex 的元数据声明，
`download_verification` 才记录 `verified_pdf`、`blocked_http`、
`non_pdf_response` 等字节级验证结果。403、418 或 HTML 响应不等于付费，
也不自动进入用户付费全文请求表。

目前的 300 条记录只是题名/摘要候选，不是正式纳入的 300 篇语料。规则已
排除题名明确为综述、纯二手 ML 预测、纯 LCA、土壤稳定、结构构件、火灾或
辐射研究的记录，并要求摘要中明确出现抗压强度及配方/养护语境。按13类固废
各抽取前两篇进行的26篇元数据人工抽查结果为：21篇可继续、1篇排除、4篇需
全文确认。该抽查由 Codex 完成，只用于检索精度审计，不属于专家 Gold，也
不能直接转成正式纳入决定。

首批50个 OpenAlex 开放地址仅作下载链路试验：13个通过 `%PDF`、大小和
SHA-256核验，32个被HTTP 403/418阻断，5个返回非PDF内容。这个结果是自动
下载端点验证，不是开放获取率或语料可得率。

对本地14篇可读取PDF执行候选字段覆盖检查：

```bash
make screen-fulltexts PYTHON=.venv/bin/python
```

这14篇均已用于修改全文筛选规则，因此统一登记为
`pilot_screening_development`，不得进入正式Gold、sealed test或RQ1泛化
证据。正则筛选只生成`include_candidate`、`exclude_candidate`和
`needs_review`优先级，不作正式纳入裁决。当前机器结果为11篇纳入候选、
2篇排除候选和1篇复核候选；这些数字不能写成正式语料纳入结果。

开放全文恢复器会尝试OpenAlex的全部PDF位置、出版社开放CDN回退地址和
PMC开放包，并继续把
`retrieval_exhausted`与付费、非开放或全文不存在区分：

```bash
make recover-open-corpus PYTHON=.venv/bin/python
```

2026-07-14重新运行恢复器后，原186篇显式PDF地址队列中139篇通过
`%PDF`、文件大小、`%%EOF`和SHA-256核验，其中86篇通过MDPI开放CDN回退
恢复；另84篇无显式PDF地址的开放元数据队列中恢复3篇（1篇既有文件、2篇
出版社回退）。这些是全文可用性结果，不是正式纳入或抽取正确率。

正式胶凝材料候选轨道不再等待可选的20篇人工筛选比较。代码冻结后，使用
`paper_id`、DOI、PDF SHA-256和解析后路径排除所有开发、历史挑战、筛选验证
及通用Gold候选角色，再按预先生成的随机秩冻结机器抽取候选：

```bash
make freeze-formal-cementitious PYTHON=.venv/bin/python
make run-formal-cementitious PYTHON=.venv/bin/python
make assemble-formal-cementitious PYTHON=.venv/bin/python
make cementitious-learning-curve PYTHON=.venv/bin/python
```

第一批24篇、后续每批12篇只是计算批次，不是预设论文样本量。每批完成后，
系统按论文分组进行重复交叉验证，并用多个MAE改进容忍度检查学习曲线是否
趋稳；若模型就绪论文不足或曲线未稳定，则继续运行下一批冻结秩论文。由于
人工Gold被放到最后，当前学习曲线只用于估计语料产出率和训练样本量，不能
作为抽取准确率或正式预测性能。

首轮冻结结果已完成：92篇候选全部运行`full_agent`，得到41篇主动弃权、
22篇运行失败和29篇`needs_review`；其中只有7篇形成24条模型就绪记录。
22个失败包括14个模型超时、6个数值模式校验失败和2个文本空字符传输失败。
按论文分组的探索性学习曲线只能使用2、3、5篇训练论文，在0.5、1.0和
2.0 MPa三种MAE改进容忍度下均未形成至少两个非虚拟算法一致的平台期。

实际模型就绪论文产出率为7/92，即7.61%（Wilson 95%区间
3.73%–14.88%）。按点估计得到20篇模型就绪论文约需263篇可运行候选PDF，
但这只是产出率外推，不是已经冻结的样本量。首轮结果说明当前应先建立新版本
适配开发集并修复传输、数值规范化、来源页选择和超时问题，再冻结新的未见
候选集；不能把同一批92篇修好后重跑并继续称为首次正式未见验证。

在37篇新恢复且未用于调规则的PDF中，已按固定种子和元数据冻结20篇独立
`screening-validation`样本。冻结后运行的机器结果为17篇
`include_candidate`、3篇`needs_review`、0篇`exclude_candidate`。这些仍
不是正式纳入结论；从冻结开始禁止根据这20篇修改全文筛选规则。

这20篇原计划只用于比较全文筛选器与人工决定的precision/recall，并不支持
RQ1通用抽取、RQ2消融或RQ3下游预测。该附加实验现已登记为
`deferred_optional_no_claim`，不再阻塞主研究，也不要求当前填写人工reference。
冻结样本、PDF哈希和空白reference表继续保留，未来若决定补充筛选器准确率，
可重新启用以下命令：

```bash
make build-screening-reference PYTHON=.venv/bin/python
```

只有重新启用这一可选附加实验时，领域人员才按
`docs/cementitious_fulltext_inclusion_protocol_v1.md`逐篇阅读全文和必要的
补充材料，填写`screening_human_reference_template.csv`。reference冻结后再运行：

```bash
make score-screening-validation PYTHON=.venv/bin/python
```

评分器才会生成盲化混淆矩阵、自动决策覆盖率、拒答率、
precision/recall/F1、specificity和已决样本准确率。当前不报告这些指标，也不
把机器筛选冒充Gold或正式验证。同一个Codex流程不得根据机器预测或现有JSON
自动填写该reference表。若未来只有一名合格领域人员完成该实验，论文中只报告
`single-expert blinded reference annotation`，不虚构双人裁决或IAA。

## 当前范围

- 统一入口以通用单元操作过程图为默认表示，可覆盖由收集、运输、分选、
  清洗、破碎、混合、分离、干燥、热处理、化学反应、浸出/萃取、生物处理、
  成型、养护、使用和末端处置组合而成的固废资源化流程
- 三个有界过程插件保留为高置信度加速器：固废替代混凝土、固废烧结分离膜，
  以及具有完整批次配方的碱激发胶凝材料
- 功能单位优先采用论文明确报告的产品或服务基准；专用案例包括
  1 m³ 合格混凝土、1 m² 膜和 1 m³ 合格处理水
- 第一版不接 DWSIM、不训练新模型、不使用大模型直接生成最终 LCI 数值
- `data/raw/demo_case.json` 是合成演示数据，不是论文结果
- 真实论文数据需要放入 `data/raw/`，并由人工建立 gold standard
- 当前不能宣称处理“任意固废论文”；扫描 PDF、无法识别为固废工艺、
  缺关键字段、单位不明或证据无法回指时会 `abstain` 或 `needs_review`

## v0.2 通用入口

同一 CLI 接收 PDF 或 UTF-8 文本，执行文档哈希、页级摄取、过程原型选择、
模型结构化抽取、逐字段证据核验、Passport 编译和确定性下游计算：

```bash
PYTHONPATH=src .venv/bin/python scripts/run_generic_agent.py \
  --input data/raw/public_cases/copper_slag_performance_2023/case_text.txt \
  --output-dir results/generic_runs/copper_text_v02 \
  --model gpt-5.6-sol \
  --reasoning-effort low \
  --model-timeout 360

PYTHONPATH=src .venv/bin/python scripts/run_generic_agent.py \
  --input data/raw/public_cases/graphite_tailings_membrane_2026/case_text.txt \
  --output-dir results/generic_runs/membrane_text_v02
```

碱激发胶凝材料适配案例也走同一入口：

```bash
PYTHONPATH=src .venv/bin/python scripts/run_generic_agent.py \
  --input data/raw/blind_tests/fourth_nature_communications_2025/sanitized_source.txt \
  --output-dir results/generic_runs/alkali_binder_adaptation
```

每次运行生成：

- `document.json`：输入哈希、页对象、扫描件检测；
- `extraction.json`：模型抽取值以及页码、表/图、原句证据；
- `passport.json`：只由已核验证据编译的 Passport；
- `downstream.json`：确定性排序、热点和 crossover；
- `run_result.json`：状态、审计日志、冲突、缺值和主动弃权原因。

正式运行路径不读取 `gold.json`。Gold 只保留在 benchmark/test 层用于外部
评价。当前两个文本案例均由已登录 Codex 模型直接生成 Passport 并驱动
下游计算；铜渣案例重现“无约束选 30%，性能约束后选 10%”，陶瓷膜案例
重现“按 1 m² 选高固废 R1.24，按 1 m³ 处理水选高通量 R3.63”的排序反转。

## ecoinvent 3.10 通用背景因子解析器

本地授权的累计 LCIA Excel 先构建为 SQLite 检索索引：

```bash
PYTHONPATH=src .venv/bin/python scripts/build_ecoinvent_search_index.py
PYTHONPATH=src .venv/bin/python scripts/validate_ecoinvent_resolver_regression.py
```

索引含 23,523 个活动和四类累计影响指标。解析器联合活动名、参考产品、
地域、单位及产品/废物流/处理服务角色进行匹配；只有高置信度候选才会
`auto_selected`，通用名称、单位冲突和负参考量误用会返回
`needs_review`。现有 16 个固定选择器已完成 16/16 dataset ID、地域、
单位和四指标数值无偏差回归。

```bash
PYTHONPATH=src .venv/bin/python scripts/query_background_factor.py \
  "electricity, medium voltage" --unit kWh --geography CN
```

三个过程插件均直接调用该索引，并在 `downstream.json` 中保留 dataset
ID、活动、参考产品、地域、单位、参考量、匹配分数和候选数量。SQLite
索引及 Excel 不进入 Git；若索引缺失或匹配不确定，正式运行会主动
`abstain`，不会静默退回演示因子。

## 运行本地演示

```bash
cd /path/to/solid_waste_lci_agent_mvp
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
PYTHONPATH=.:src .venv/bin/python scripts/run_demo.py
PYTHONPATH=.:src .venv/bin/python scripts/build_uci_downstream_benchmark.py
PYTHONPATH=.:src .venv/bin/python scripts/run_tests.py
```

完整重建铜渣应用验证、Word 报告和 PDF：

```bash
PYTHONPATH=src .venv/bin/python scripts/reproduce_copper_slag_case.py --render
```

完整重建石墨尾矿陶瓷膜应用验证、Word 报告和 PDF：

```bash
PYTHONPATH=src .venv/bin/python scripts/reproduce_graphite_membrane_case.py --render
```

若同时重跑已登录模型的结构化抽取与冲突识别：

```bash
PYTHONPATH=src .venv/bin/python scripts/reproduce_graphite_membrane_case.py --with-llm --render
```

也可以使用 `make test`、`make copper-slag`、`make copper-slag-render`、
`make graphite-membrane` 或 `make graphite-membrane-render`，并通过
`PYTHON=.venv/bin/python` 指定解释器。完整模型链可使用
`make graphite-membrane-llm-render`。

## 配置 API

不要把密钥写入代码或提交到 Git。你在另一个终端中执行 `export OPENAI_API_KEY=...`，不会自动进入当前已经运行的 Codex 进程，因此 Codex 侧仍可能显示 `not_set_in_codex_process`。最稳妥的方式是：

1. 在你启动 Codex 的同一个终端中设置环境变量；或
2. 写入 `~/.zshrc` 后重新打开终端并重新启动 Codex；或
3. 只对一次命令传入：

```bash
OPENAI_API_KEY='真实密钥' OPENAI_MODEL='你确认可用的模型ID' python3 scripts/test_api.py
```

不要把真实密钥发到聊天中。

如果 Codex App 使用 API key 登录但没有导出 `OPENAI_API_KEY`，本项目会自动回退到已登录的 Codex CLI。该模式读取 Codex 自己的认证状态，但不会把密钥复制到项目目录或输出日志。

## 代码结构

- `src/solid_waste_lci_agent/schema.py`：输入、证据、前景流和结果结构
- `src/solid_waste_lci_agent/normalize.py`：单位、干湿基转换
- `src/solid_waste_lci_agent/checks.py`：质量和元素守恒检查
- `src/solid_waste_lci_agent/process_model.py`：矿物固废建材过程原型
- `src/solid_waste_lci_agent/lca.py`：透明排放因子简化 LCA
- `src/solid_waste_lci_agent/copper_slag_lca.py`：铜渣混凝土多指标、
  性能约束和解析 crossover 计算
- `src/solid_waste_lci_agent/graphite_membrane_lca.py`：陶瓷膜制造与
  处理水双功能单位、泵送能耗、预处理和寿命 crossover 计算
- `src/solid_waste_lci_agent/background_catalog.py`：openLCA JSON-LD 背景过程索引
- `src/solid_waste_lci_agent/ecoinvent_excel.py`：累计 LCIA 工作簿的精确活动/地域/产品匹配
- `src/solid_waste_lci_agent/factor_store.py`：带来源和状态的排放因子注册表读取
- `src/solid_waste_lci_agent/passport.py`：Waste Valorization Passport
  的确定性字段和基准检查
- `src/solid_waste_lci_agent/llm_client.py`：无第三方 SDK 的 HTTP 客户端
- `src/solid_waste_lci_agent/workflow.py`：direct/schema/agent 三种流程
- `src/solid_waste_lci_agent/evaluate.py`：抽取、物理和下游指标
- `scripts/run_demo.py`：端到端本地演示
- `scripts/build_uci_downstream_benchmark.py`：使用本地 UCI 混凝土数据建立“固废掺量—强度约束—筛查 GWP”下游验证夹具
- `scripts/check_api_env.py`：只显示 API 是否存在，不输出密钥
- `scripts/test_api.py`：可选 API 连通性测试
- `scripts/audit_background_databases.py`：数据库哈希、过程索引和缺口审计
- `scripts/build_ecoinvent_factor_registry.py`：从用户工作簿抽取 IPCC 2021 GWP100 因子
- `scripts/build_ecoinvent_cml_factor_registry.py`：一次扫描抽取 CML
  GWP100、ADP fossil、HTP 和 ADP elements
- `scripts/compare_background_factor_scenarios.py`：比较论文因子与 ecoinvent 版本下的路线排序和热点
- `scripts/build_silva2023_performance_case.py`：从公开论文表格和图中
  建立铜渣真实配方—强度—耐久性案例
- `scripts/build_copper_slag_passports.py`：分别编译质量替代与体积替代
  两个可审计 Passport
- `scripts/analyze_copper_slag_downstream.py`：执行性能约束、多指标负担
  转移、数据库版本和 allocation/能耗/运输 crossover
- `scripts/build_graphite_membrane_case.py`：建立 Li et al. 2026 的四个
  1300 °C 配方，并保留浓度、样品编号和 FRR 的原文冲突
- `scripts/build_graphite_membrane_factor_registry.py`：抽取中国电力、
  铝土矿、氧化铝和玉米淀粉的四类累计 LCIA 因子
- `scripts/analyze_graphite_membrane_downstream.py`：比较 1 m² 膜与
  1 m³ 处理水排序，执行 162 个参数情景并求解预处理和寿命阈值
- `scripts/run_graphite_membrane_extraction_benchmark.py`：调用 Codex
  已登录模型抽取原始配方/通量/冲突字段，并验证下游排序和寿命阈值

## 免费背景数据库进度

已实际下载并校验：

- USLCI 1.2026-06.0：JSON-LD 与 `.zolca`；
- U.S. Electricity Baseline 1.2025-06.0；
- NIST Construction Materials（CONMAT）；
- TRACI 2.2（FEDEFL 1.3，无基础流）。

本地共索引 3,259 个背景过程。当前可覆盖中国电力代理过程、美国电力、
水泥、矿渣水泥、骨料、柴油卡车运输和部分废物处理；仍缺粉煤灰、
钢渣/铜渣、氢氧化钠和硅酸钠。详细清单见
`data/background_databases/database_manifest.csv`。

用户提供的 ecoinvent 3.9.1 和 3.10 工作簿已作为累计 LCIA 因子表接入。
两个版本的 16 个指定活动均已成功抽取；3.10 作为主筛查来源，3.9.1
用于版本敏感性。它们不是完整 LCI 数据库，因此能够替代排放因子查找，
但不能执行供应链遍历或完整产品系统重建。CML-IA August 2016 工作簿
作为方法参考保存，不作为背景过程库。

当前 GPC 案例的背景因子敏感性结果表明：替换骨料、NaOH、硅酸钠和运输
因子后，12 个配方的 partial GWP 绝对值改变，但各强度等级的最优配方、
排序和最大热点没有改变。这个结果说明代码链路已经打通，也说明该干净
案例尚不足以单独承担论文所需的“决策改变”应用验证。

在 UCI 混凝土的 317 个强度合格固废配方中，ecoinvent 3.9.1 与 3.10
没有改变全局最低 GWP 候选，但使 185 个配方的名次发生变化，最大移动
14 位，前 20 名重合 19 个。该结果可作为数据库版本影响近似候选排序的
下游验证夹具，但因 UCI 数据不包含运输、养护和明确外加剂化学信息，
仍不能替代正式过程 LCA 案例。

## 铜渣下游应用验证

当前已把两个 2023 年公开案例连接为一个下游验证：

- De Pedro et al. 提供 cradle-to-gate 边界、40 km 水泥运输、25 km
  铜渣运输、0.85% 经济分配和 0.613 kg copper/kg slag 假设；
- Silva et al. 提供 0/10/20/30 vol% 铜渣替代水泥的真实配方、28–118 d
  抗压强度、水吸收率和孔隙率。

主要结果：

- 使用 ecoinvent 3.10 CML 因子重建 De Pedro 的 20.7 MPa、15% 配方，
  GWP 降幅为 12.63%，与论文报告的 12.41% 相差 0.22 个百分点；
- 如果忽略性能，GWP 最低的是 30 vol% 铜渣；加入 28 d 强度 ≥25 MPa
  后，选择变为 10 vol%；若仅允许长期 118 d 达标，可选到 20 vol%，
  但加入水吸收率和孔隙率后又回到 10 vol%；
- 在论文的 0.85% 经济分配下，10 vol% 配方的 GWP 和 ADP fossil 分别
  下降 8.32% 和 7.00%，但 HTP 上升 11.12%，ADP elements 上升
  131.31%；
- 10 vol% 配方的 allocation crossover 分别约为 GWP 18.49%、
  ADP fossil 8.08%、HTP 0.289% 和 ADP elements 0.051%。因此同一个
  0.85% 假设位于气候/化石资源阈值以下，却已越过毒性/金属资源阈值；
- GWP 优势在当前因子下可容忍约 0.80 kWh/kg 铜渣加工电耗或约
  4,863 km 铜渣运输，说明本案例中真正改变决策的不是运输，而是
  性能约束和多指标分配规则。

关键输出：

- `results/copper_slag_downstream_summary.json`
- `results/copper_slag_multiimpact_screening.csv`
- `results/copper_slag_crossover_thresholds.csv`
- `results/copper_slag_performance_multiimpact_crossover.png`
- `data/processed/copper_slag_passports.json`

该案例显示，单一 GWP 排序会选中性能不合格或发生显著毒性/资源负担
转移的方案。抽取准确率只用于确认数据进入模型的链路，不作为主要结果。

## 石墨尾矿陶瓷膜下游应用验证

第二个真实案例来自 Li et al. 2026，覆盖石墨尾矿/粉煤灰与铝土矿共同
制备陶瓷膜、再用于含油废水处理的非混凝土过程族。四个 1300 °C 配方
的固废含量为 11.76–47.06 wt%，稳态通量由 909.66 降至
79.99 L m⁻² h⁻¹。

主要结果：

- 在固废上游 cut-off、预处理电耗为零的基准情景下，按 1 m² 膜制造
  影响评价，四类环境指标均选择 47.06 wt% 固废的 R1.24；按 1 m³
  截留率不低于 98% 的处理水评价，四类指标均改为选择 R3.63；
- R1.24 相对 R3.63 的单位面积 GWP 低 1.18%，但单位处理水 GWP 高
  105.10%。按 GWP 计算，R2.05、R1.51 和 R1.24 分别需要约
  1.62、3.66 和 11.24 倍寿命才能抵消稳态通量差距；
- R1.24 与 R3.63 的固废预处理电耗 crossover 约为
  0.0307 kWh/kg waste（GWP）、0.0417（ADP fossil）、0.0745（HTP）
  和 0.0636（ADP elements）。因此 0.1 kWh/kg 情景会使单位面积排序
  也回到 R3.63；
- 在支撑体质量、烧结电耗、预处理电耗、寿命和数据库版本组成的
  162 个情景中，单位面积 GWP 有 54 个情景选择 R1.24、108 个情景
  选择 R3.63；单位处理水的四类指标在全部情景中均选择 R3.63；
- 原文的 200/1000 mg/L、R3.61/R3.63，以及“全部 FRRchem ≥90%”
  与 Table 3 计算值约 90/89/88/87% 的冲突均保留为未决字段。严格按
  Table 3 的 FRR≥90% 门槛只保留 R3.63，而按正文叙述口径则保留四个
  配方。

当前 Codex CLI 模型链运行记录为 `gpt-5.6-sol`、prompt
`graphite_membrane_v0.1`：4 个样品编号和 36 个数值字段全部精确匹配，
三类来源冲突全部检出；由模型输出计算的 1 m²/1 m³ 最优配方与人工 gold
一致，R1.24 寿命 crossover 的绝对误差为 0。该结果仅作为单篇结构化
转录文本的链路验证，不作为跨文献泛化结论。

关键输出：

- `results/graphite_membrane_downstream_summary.json`
- `results/graphite_membrane_multiimpact_screening.csv`
- `results/graphite_membrane_sensitivity_scan.csv`
- `results/graphite_membrane_lifetime_crossover.csv`
- `results/graphite_membrane_processing_crossover.csv`
- `results/graphite_membrane_functional_unit_crossover.png`
- `results/graphite_membrane_extraction_benchmark.json`
- `results/graphite_membrane_extraction_prediction.json`
- `data/processed/graphite_membrane_passport.json`

该案例把“最大固废掺量”与“单位服务环境最优”分开，并将缺失的多周期
寿命转换为可实验验证的门槛。当前仍缺清洗剂、乙醇、PVA、成型与组件
装配清单，以及实际工业预处理电耗。

## 重要限制

演示中的排放因子、产品收率和工程参数只是软件测试夹具。它们不能作为论文结果，也不能替代 ecoinvent、公开排放因子或实验数据。正式 benchmark 必须采用公开来源和专家复核的案例记录。

当前本地 UCI 数据共有 1,030 条配方，其中 798 条包含矿渣或粉煤灰；在强度不低于 40 MPa 的软件测试条件下有 317 条候选。这个数据可以验证“下游性能约束和路线排序”代码，但不能替代文献前景 LCI 金标准。

当前公开文献抽取 smoke test 已覆盖三个结构化案例：

- Shi et al. 2021, fly-ash geopolymer concrete Supplementary Table S3：12 行、120 个字段，当前运行精确匹配 100%；
- De Pedro et al. 2023, copper-slag concrete Table 3：16 行、112 个字段，当前运行精确匹配 100%。
- Silva et al. 2023, copper-slag performance Tables 3/4 and digitized Figure 5：
  4 行、48 个数值字段，并正确识别 volume replacement 与 crushing/milling，
  当前运行精确匹配 100%。

这些结果只证明干净表格和已数字化图表的结构化复制链路可运行，不能当作
跨文献泛化性能。

## v0.5 通用单元操作图

为避免“每增加一篇论文就增加一个案例插件”，统一入口新增
`unit_operation_graph` 回退路径。它把陌生固废工艺拆成有限的可复用单元操作：
收集、运输、分选、清洗、破碎、混合、分离、干燥、热处理、化学反应、
浸出/萃取、生物处理、成型、养护、使用和末端处置。论文中的物流通过
有向图连接，而不是绑定某一种废物名称。

通用引擎只在以下条件同时满足时输出数值结果：主产品基准明确、各操作的
输入与输出质量闭合、能源密集步骤具有实测能源清单、外购投入能够高置信度
映射到本地 ecoinvent 索引、共产品分配规则由来源明确给出。否则仍生成带页码
和原句证据的过程图与缺口清单，但状态为 `needs_review`，不会用温度估算热耗、
用收率反推缺失物流或用大模型选择分配规则。

这一结构扩大的是“可表示和可审计的工艺范围”，不是承诺所有论文都能直接
得到完整 LCA。不同论文之间通常不再需要新建主流程；只有出现现有单元操作
无法表达的新物理机制时才扩展本体。

## v0.6 通用优先路由

第六篇冻结代码盲测暴露出专用插件的关键词可能抢占通用过程图。例如，回收
论文中用于样品处理的 `membrane` 和 `filtration` 曾使路由器错误选择膜插件。
该盲测结果已原样封存在
`results/blind_tests/sixth_nature_communications_2024/`，没有事后改写。

v0.6 将 `unit_operation_graph` 设为可识别固废工艺的默认主路由。专用插件
不再凭单个高权重词触发，而必须同时满足其数据契约的多组正向证据，例如：

- 混凝土替代插件同时要求胶凝/混凝土语境、替代关系、强度指标和配合比；
- 膜插件同时要求膜语境、通量/截留/跨膜压差指标和制膜/烧成清单；
- 碱激发插件同时要求碱激发材料、胶凝产品和激发剂信息。

如果多个专用契约同时命中，或只有零散专用词而没有完整契约，系统回到通用
过程图；没有固废与加工过程共同证据时才判为 `unsupported`。这项修改解决的
是跨工艺路由，不是为第六篇论文新增规则。冻结后的下一篇陌生论文才可用于
评价 v0.6 的样本外迁移。

## v0.7 结构传输规范化

第七篇冻结盲测正确进入通用过程图，但模型把部分未报告证据的 `locator`
返回为 `null`，冻结版 normalizer 随后在本地严格校验处失败。原始失败已封存
在 `results/blind_tests/seventh_nature_communications_2025/`。

v0.7 对证据对象执行确定性规范化：空 `locator` 转为 `not reported`，空
`quote` 转为空字符串，兼容 `verbatim`/`text` 引文键，数字页码字符串转为
整数，并删除结构化模型偶发返回的额外证据键。该层只修复数据传输格式，不
补写任何工艺数值或证据内容。第七篇后续运行只属于 adaptation；v0.7 的正式
样本外评价必须使用重新冻结后选择的新论文。

## 当前 MVP 验收状态

第八篇冻结代码盲测位于
`results/blind_tests/eighth_nature_communications_2025/`。该论文属于此前
未用于开发的矿物—电化学回收工艺。统一入口在不读取 gold、不增加案例插件
且不修改冻结代码的条件下，生成了 21 条物流、6 个单元操作、4 个性能指标、
2 个来源冲突以及可审计 Passport。由于质量闭合、能源、共产品分配和背景
因子不完整，系统保持 `needs_review`，没有输出不受证据支持的 LCIA 数值。

据此，当前版本已达到“通用固废论文筛查 Agent MVP”的验收条件：统一 PDF/
文本入口、页码和原句证据、通用过程图、模型结果直接编译 Passport、确定性
闭合与背景映射检查，以及缺值时安全停机。尚未达到的是“任意固废论文自动
完成 LCA”；完整数值结果仍取决于论文是否公开闭合物料、能源、功能单位、
分配规则及可匹配背景流。

运行时可通过 `--model`、`--reasoning-effort` 和 `--model-timeout` 固定模型
配置。Codex CLI 超时会被转换为紧凑的结构化抽取错误并进入既有重试/失败
流程，不再将整段论文提示词写入未捕获异常。

## 20条跨工艺决策保持验证（v2）

原先的12条并不是预先规定的正式样本量，而是首批34篇冻结候选中通过
严格题目构建器的数量。为执行固定20条方案，本项目保持题目构建提示词、
schema和validator不变，机械合并：

- 首批严格通过的12条；
- 预冻结补充队列中按顺序通过的7条；
- 1篇此前未用于调参的 Science Advances 混合纺织废物化学回收论文。

最终20条覆盖6个工艺族和5类决策题。Agent输入清单不含机器临时答案、
证据答案或packet路径；统一输入哈希和方法代码均在运行前冻结。三种方法已
在相同20条上完成运行：

- Agent：13条回答，7条 `needs_review`；
- Direct LLM：20条回答；
- 关键词规则：20条回答；
- 三种方法均无技术异常。

上述数量只表示覆盖和拒答行为，不是正式正确率。与机器临时锚点的一致率
只能用于检查评价链路，不能证明方法优越性。根据自动验证优先的v2评价
政策，这20条机器运行已经完成，不再由新增人工标注阻塞Agent完成、论文
写作或绘图。当前0/20的独立Reference仅作为可选的claim upgrade：只有
未来需要声明正式决策准确率、方法优越性、错误接受率或risk–coverage时
才补充。项目已有另一组20条中文单专家Reference，已完成跨工艺事实锚点的
描述性准确率评价，因此写作前新增人工标注要求为0条。

关键文件：

- `configs/decision_method_run_v2.json`
- `data/corpus/decision_preservation_v1/decision_agent_input_manifest_v2_final20.csv`
- `results/decision_preservation_v1/decision_question_packet_final20_audit_v2.json`
- `results/decision_preservation_v1/decision_method_batch_audit_v2_final20.json`
- `results/decision_preservation_v1/decision_machine_provisional_evaluation_v2_final20.json`
- `outputs/decision_preservation_v1/决策保持验证_单专家盲法Reference工作表_v2_20条.xlsx`
- `configs/minimal_human_agent_evaluation_v2.json`
- `docs/top_journal_agent_evaluation_redesign_v2.md`

如果未来选择升级为正式决策准确率，Reference填写完成后的可选入口为：

```bash
.venv/bin/python scripts/run_decision_validation_final_gate_v2.py
```
