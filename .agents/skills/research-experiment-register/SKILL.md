---
name: research-experiment-register
description: 将已打磨的科研实验登记为可验证的 OpenSpec change，并区分协议登记、验证、冻结和运行授权；不负责启动实验。
---

# Research Experiment Register

这是 `research-experiment-loop` 的注册和冻结关口。先读取 [openspec-contract.md](../research-experiment-loop/references/openspec-contract.md) 与 [document-contracts.md](../research-experiment-loop/references/document-contracts.md)。

- 设计稳定即可以登记 OpenSpec，即使用户明确要求 `design_only`；只有执行授权缺失时才保持 `execution_authorized: false`，不能因此丢失协议记录。
- 首次使用在仓库根目录运行 `openspec init --tools codex`，然后运行 `openspec new change <stable-slug> --schema spec-driven`；change 创建后分别读取 `openspec instructions <artifact> --change <id>`，artifact 为 proposal、specs、design、tasks。
- 按 schema 写 proposal、至少一个 `specs/<capability>/spec.md` delta、design、tasks 和必要的 observation/result；OpenSpec ID 与 ACTIVE_PLAN、PROGRESS、manifest 互相引用。
- 运行 `openspec status --change <id> --json` 和 `openspec validate <id> --type change --strict --no-interactive`，再运行 `python scripts/ops/validate_research_loop.py`。CLI 通过只表示文档结构有效；记录 `openspec_validation: passed`，未决科学问题保持原样。
- 用户已确认设计且没有未决问题时，记录 `design_confirmed`、`protocol_frozen`、`design_decision_ref` 和 `protocol_sha256`，设为 `frozen`。运行授权独立记录 `execution_authorized` 与 `execution_decision_ref`；冻结不要求新授予执行权，也不自动授予执行权。授权已在前文给出时直接引用，不重复问。
- 冻结后只允许按变更记录修改；任何假设、比较臂、指标或数据口径改变都回到 plan/grill，不能在运行中悄悄改协议。
