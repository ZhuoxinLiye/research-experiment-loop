---
name: research-cloud-writeback
description: 从 GitHub 读取实验进展，并按项目规范交回云端形成的规划建议和文献调研。
---

# 云端科研文档写回

## 接手问题

记录本轮读取的分支和提交。能运行 `scripts/ops/research_context.py` 时用它定位实验。只有文件读取能力时，读 `docs/research/CURRENT.md` 顶部 YAML 中的主要实验、记录日期、阻塞与下一步，再只取该实验的交接页或运行记录。回答进度时给出仓库记录的日期和证据路径。需要借鉴旧实验时按问题检索归档，跟到原报告与后续修订，保留失败实验中仍成立的发现。

## 按产物选路径

- **规划建议**先按问题或实验 ID 查已有草稿。在原文补充，或在 `docs/drafts/<日期>-<主题>.md` 建议题。写清依据、建议改哪一步、哪种观察会推翻提议、尚需谁决定。用户已明确采纳时引用决定及日期，按仓库的规划流程衔接日期协议和 `ACTIVE_PLAN.md`。不越过既有授权。
- **检索线索**写入 `docs/literature/notes/`。记录问题、检索范围、原文入口、已读小节和待查项。若只能看到摘要或无法完成引文回查，保留为线索。
- **有全文证据的调研**按[论文主张核查](../research-literature-claims/SKILL.md)写主张卡或综述，按[主张卡模板](../research-literature-claims/references/claim-card.md#核对可能的-overclaim)记录可能的 overclaim。回查原句并更新文献索引 `docs/literature/README.md`。若索引已有同题文档而快照缺正文，交回完整 checkout 补充原件。

## 交回文档

只查进度时直接回答。需要写回时，将所依据的研究记录链接、依据的提交和仍待核验的内容随文档交回。检索结论注明适用范围，遇到相反证据链接旧记录及修订理由。提交前读取目标文件最新版本，合并并发编辑，同题优先更新已有文档。正式状态变更须在含历史证据的完整 checkout 运行 `scripts/ops/check_research_docs.py`。仅有 GitHub 文档快照时，注明仍需在实验主机核验的项目。

用当前会话获准的 GitHub 提交或 PR 方式交付。只有读取能力时，返回目标路径及完整 Markdown 或补丁，列出待运行的校验。有写入能力时，核对远端提交包含预期的文件和索引，给出提交或 PR 链接、实际运行的校验和待办。
