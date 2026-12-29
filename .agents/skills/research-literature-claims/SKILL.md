---
name: research-literature-claims
description: 核对论文全文，为研究问题整理可回查的主张、先例与证据。
---

# Research Literature Claims

本技能是 research 套件的文献关口：把一篇论文“声称了什么、凭什么、在什么条件下成立”写成可回查的主张卡，再在多篇论文之间判断共识与分歧。

## 两种用法

- **单篇**：给一篇论文（arXiv 号、PDF 链接或本地 PDF），产出完整主张卡。
- **多篇**：给一个问题（或一组论文），产出每篇的问题导向主张卡和一份共识与分歧综述。用户说“快速看看主流观点、共识或矛盾”时用这种。“快速”只表示每篇只抽与问题相关的主张，不表示跳过核对。

## 原文规则（两种用法都适用，research-close-reading 也适用）

1. **取全文**：运行 `python3 scripts/literature/fetch_paper.py <arXiv 号|PDF 链接|本地 PDF>`，结果写到 `docs/literature/.cache/<编号>/`（git 忽略，不提交他人论文全文）。
   - 正文读 `fulltext.md`。每段以编号开头：`[S3.SS1.p2]` 是第 3.1 节第 2 段，`[S4.T1]` 是表 1，`[S3.E5]` 是式 5，`[A2…]` 是附录，`[bib.bib12]` 是参考文献。没有 arXiv HTML 时，`[p5.3]` 是 PDF 第 5 页第 3 块。
   - 末尾的 `## [uncovered]` 一节是解析时没有归位的段落，必须看，对照 PDF 或 LaTeX 源码读。
   - 公式或表格有疑问时对照 `src/` 里的 LaTeX 源码；图看 `paper.pdf` 对应页的图像。
2. **会转述网页的工具只用来找论文**：WebFetch 这类工具由小模型按提问转述网页内容，只用于找论文和看元数据，不用于读主张。检索用 WebSearch 或 arXiv API。
3. **原句格式与回查**：原句一律写成 `[编号]：“英文原句”`，原句内部的弯引号保留；强调用加粗或「」，不用弯引号包中文。其他来源的写法见 [claim-card.md](references/claim-card.md)“引用的写法”。写完运行 `python3 scripts/literature/check_quotes.py <卡片> <fulltext.md …>`：NOT FOUND、WRONG ANCHOR、UNKNOWN ANCHOR 必须改正或删除后才能交付；没绑定编号的英文引文只作提示，能补编号的补上。
4. **阅读范围逐篇登记**：分全文、部分小节（写明哪几节）、仅摘要三种。仅摘要时只能写“读过摘要”，不得给出方法或证据层面的判断，也不得进入共识表。
5. **模型记忆不是来源**：凭记忆提到的论文或数字，标“记忆，未核对”；取到原文核对后才能去掉这个标记。
6. **几种标记**：只出现在图上的数字标“读图”；论文没写的写“未写明”；没测的写“未测”；缺少证据不是反证。
7. **会议归属与版本**：按 claim-card.md“会议归属核实的退路”的顺序核实并写明用了哪一种，都没有就写“仅 arXiv”；同时记录版本号和取得日期。
8. **只读**：不登记实验，不改 `CLAIMS.md`、ADR、`CURRENT.md`、`DIRECTION.md`；读出的实验想法交给 [research-experiment-plan](../research-experiment-plan/SKILL.md)。引用本仓库结论的写法见 claim-card.md“引用的写法”。

## 单篇：主张卡

0. **分诊**：读标题、摘要、图和结论，只决定读不读、读哪几节；分诊所得不写成主张。
1. **填字段**：按本轮问题确定核对范围（完整卡覆盖各项独立贡献，问题导向卡只覆盖相关贡献），按 [claim-card.md](references/claim-card.md) 填写各字段。
2. **有界表述与 overclaim**：先据方法、实验及相关附录写证据支持的有界表述，再对照摘要和引言贡献，按[判定规则](references/claim-card.md#核对可能的-overclaim)记录可能的 overclaim。
3. **十类检查**：按 [reading-checks.md](references/reading-checks.md) 逐类检查，每条标“作者承认”或“读者推断”，细节只写在问题表。
4. **主线相关的主张**：加填“最大替代解释”和“最省成本的证伪方式”。
5. **代码核对**：只在要复现、要当基线或主张依赖实现细节时做，差异记入表述问题第 5 类。

产物写到 `docs/literature/cards/<编号>-<短名>.md`；已有同一篇的卡就补充，不另建。最后在 `docs/literature/README.md` 的索引里加一行。

## 多篇：共识与分歧

流程、分级和模板见 [consensus.md](references/consensus.md)。产物写到 `docs/literature/syntheses/<日期>-<短名>.md`，索引同上。

综述用于提出或改变研究方向时，写方向页或冻结改变方向的设计之前，它必须通过 `python3 scripts/literature/check_synthesis.py <综述>`，见[用于方向转变的综述](references/consensus.md#用于方向转变的综述)。讨论阶段可以先派检索，但不强制。

## 并行子代理

多篇用法可以把每篇分给一个子代理。派发提示词里必须写明：

- 读本 SKILL.md、claim-card.md 和 reading-checks.md；
- 用 `fetch_paper.py` 取全文，不用 WebFetch 读主张；
- 只抽与问题表相关的主张，但每条都走单篇步骤 1、2；
- 按 claim-card.md 的格式交回卡片，自己先跑 `check_quotes.py`，并报告阅读范围。

主代理收到后再跑一次 `check_quotes.py`，没通过的条目不进入综述。

## 向用户汇报

表达遵循 [research-grill](../research-grill/SKILL.md)“面向用户的表达”一节。另外，“未找到”不写成“没有”；论文术语首次出现时给英文和一句定义。
