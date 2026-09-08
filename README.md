# Research Experiment Loop

一套同时适用于 Codex 和 Claude Code 的科研实验记录流程。它把研究任务分为：

1. 基于当前状态和证据的设计审问；
2. OpenSpec 实验登记与协议冻结；
3. 有授权条件下的可恢复运行；
4. 结果完整性、实现语义和可复现性复核；
5. 更新当前方向、主张、ADR 和下一步动作。

## 安装

将 `.agents/skills/` 合并到目标仓库的 `.agents/skills/`，将 `.claude/skills/` 合并到
目标仓库的 `.claude/skills/`。Claude Code 会自动发现项目级 `.claude/skills/`；Codex
可按本地技能加载方式使用 `.agents/skills/` 中的技能。不要复制本包中的真实实验记录。

首次使用 OpenSpec 时，根据客户端执行：

```bash
openspec init --tools claude,codex
```

## 入口

- `research-experiment-loop`：根据用户意图选择规划、登记、运行、复核或对齐。
- `research-experiment-plan`：先审计当前状态，再进行中文设计审问；默认只设计。
- `research-experiment-register`：创建并验证 OpenSpec change；登记不等于执行授权。
- `research-experiment-run`：只运行已冻结且明确授权的实验。
- `research-experiment-review`：审计结果、实现语义和可复现性。
- `research-experiment-reconcile`：统一当前状态、方向、主张、ADR 和导航。
- `research-grill`：独立进行研究假设和实验设计审问。
- `handoff`：跨对话、agent 或主机保存和恢复长周期任务。

项目必须提供五份当前事实源：`docs/research/CURRENT.md`、`DIRECTION.md`、
`ACTIVE_PLAN.md`、`PROGRESS.md` 和 `CLAIMS.md`。模板格式见
`.agents/skills/research-experiment-loop/references/document-contracts.md`。

## 校验

把 `scripts/ops/validate_research_loop.py` 和测试复制到目标仓库后运行：

```bash
python -m unittest discover -s tests -p test_research_loop_validation.py -v
python scripts/ops/validate_research_loop.py --require-openspec
```

实验日志 hook、GitBook 导航和 ADR 编号属于目标仓库的可选集成；技能不会假设固定
主机、数据集、模型、GPU、聊天记录或实验结果。

## 设计原则

协议、运行身份、原始产物、结果解释和当前判决各有唯一 owner。`design_only` 不会
启动运行；无效结果与负结果分开；旧计划和 ADR 通过 `superseded` / `historical`
保留来源；中文提问先解释英文术语和内部代号，再要求用户作研究取舍。

## 许可

本仓库自己的新增内容采用 MIT。部分表达规则改编自 Matt Pocock 的 `skills` 项目，
其许可和署名见 [NOTICE](NOTICE)。OpenSpec 的工具和文档不随本仓库重新分发。
