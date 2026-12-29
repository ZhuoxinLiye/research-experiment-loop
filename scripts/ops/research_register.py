#!/usr/bin/env python3
"""Register an experiment protocol without the OpenSpec CLI, check it, or print its freeze hash.

The directory layout is the OpenSpec change layout (``openspec/changes/<id>/``
with proposal.md, design.md, tasks.md and specs/<capability>/spec.md), so a
project can install the OpenSpec CLI later and keep every registration.

  python3 scripts/ops/research_register.py new <change-id> [--capability NAME]
  python3 scripts/ops/research_register.py check <change-id>
  python3 scripts/ops/research_register.py digest <change-id>

``new`` writes templates whose open slots carry a marker; ``check`` fails while
any marker is left, so an unfilled scaffold cannot be validated or frozen.
Registration never grants permission to run anything.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from research_profile import load_profile  # noqa: E402
from validate_research_loop import SLOT_MARKERS, protocol_digest, structure_errors  # noqa: E402

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
TEMPLATES = {
    "zh": {
        "proposal.md": """## Why

【待填】要决定的问题是什么，为什么现在做。写清本实验结束时希望决定的事，以及不同结果分别把研究带向哪里。

## What Changes

- 【待填】新增的测量、对照或分析。
- 不在本次范围内：【待填】

## Capabilities

### New Capabilities
- `{capability}`: 【待填】这份协议约束的可验证行为。

### Modified Capabilities

## Impact

- 主张与反证条件：【待填】主张原文；哪个数、哪个阈值会否定它。
- 受影响的代码、数据和已有结论：【待填】
""",
        "design.md": """## Context

【待填】已有证据（路径和数字）、相关的旧实验及其状态。

## Goals / Non-Goals

- 目标：【待填】
- 非目标：【待填】

## 假设与结果分支

【待填】每个假设对应的预注册判定规则：看哪个数、阈值多少、落在各区间时走哪个分支。没有分支覆盖的结果按设计缺陷处理。

## 实验条件与公平性

【待填】各实验条件、基线、随机基线；同一数据、同一预算、同一种子、同一提示词如何保证。

## 对照

【待填】主比较需要的基线。额外的控制条件（正对照或负对照）除主比较外默认最多一个，只在它能排除单独就可能翻转主判决的风险时加；不加时写“不加”和一句理由。

## 统计

【待填】分析单位、配对关系、判定看哪个数。默认直接报告数值和差值；置信区间、重抽样、多重比较校正不是必填，用到时写明算法。

## 混杂与替代解释

【待填】候选混杂分诊：单独就能造出或抹掉预期大小效应的，写明怎样控制（计入上面的控制条件名额）；其余各写一行，标“已知、暂不控制”，不另开实验。

## 先例

【待填】最接近的已有工作及差别；属于方向转变时链接文献综述并写明设计因此做的修改，或记录用户决定跳过的原话和日期并标“文献未核查”。

## 实现语义

【待填】代码实际怎样计算每个量；参数生效的自检；数据切分、样本键、种子。

## 成本与最便宜的先做检查

【待填】完整计划的资源；能最先否定想法的最小切片。

## 预期产物与复现

【待填】运行目录、manifest、原始产物、报告；重算主要指标的命令与容差。

## 停止规则与失败分支

【待填】何时停止；资源不足、中断、结果无效时怎么处理。

## 用户决定记录

| 日期 | 决定 | 原话或来源 |
| --- | --- | --- |
| 【待填】 | 【待填】 | 【待填】 |
""",
        "tasks.md": """## 1. 运行前检查

- [ ] 1.1 【待填】能由命令、测试或完整性脚本验证的检查

## 2. 运行

- [ ] 2.1 【待填】

## 3. 复核

- [ ] 3.1 从原始产物独立重算主要指标，记录命令、输入摘要与差值
""",
        "spec.md": """## ADDED Requirements

### Requirement: 【待填】一条可验证的协议要求
协议 SHALL 【待填】。

#### Scenario: 【待填】场景名
- **WHEN** 【待填】条件
- **THEN** 【待填】可观察的结果
""",
        "marker": "【待填】",
        "next": "按模板填写四份文件；填完运行 check，再运行项目校验命令。登记不等于执行授权。",
    },
    "en": {
        "proposal.md": """## Why

[TO FILL] The decision this experiment informs and why now: what should be decided when it ends, and where each outcome leads.

## What Changes

- [TO FILL] New measurements, controls or analyses.
- Out of scope: [TO FILL]

## Capabilities

### New Capabilities
- `{capability}`: [TO FILL] the verifiable behaviour this protocol fixes.

### Modified Capabilities

## Impact

- Claim and falsification: [TO FILL] the claim as worded; which number and threshold would refute it.
- Affected code, data and earlier conclusions: [TO FILL]
""",
        "design.md": """## Context

[TO FILL] Existing evidence (paths and numbers), related earlier experiments and their status.

## Goals / Non-Goals

- Goals: [TO FILL]
- Non-goals: [TO FILL]

## Hypotheses and result branches

[TO FILL] The pre-registered decision rule for each hypothesis: which number, which threshold, which branch. A result no branch covers is a design defect.

## Conditions and fairness

[TO FILL] Conditions, baselines, the random baseline; how data, budget, seeds and prompts are held equal.

## Controls

[TO FILL] Baselines the main comparison needs. Beyond the main comparison, at most one extra control condition (positive or negative) by default, added only if it rules out a risk that could flip the main verdict on its own; if none, write "none" and one line why.

## Statistics

[TO FILL] Unit of analysis, pairing, which number decides. By default report values and differences directly; interval methods, resampling and multiple-comparison correction are optional — state the method when used.

## Confounds and alternative explanations

[TO FILL] Triage the candidates: one that alone could produce or erase an effect of the expected size gets a control (counted in the control budget above); every other one gets a single line marked "known, not controlled" and no extra experiment.

## Prior work

[TO FILL] Closest existing work and the difference. For a change of direction, link the literature synthesis and state what the design changed because of it, or record the user's decision to skip (words and date) and mark "literature not checked".

## Implementation semantics

[TO FILL] How the code computes each quantity; the self-check that parameters take effect; splits, sample keys, seeds.

## Cost and the cheapest kill

[TO FILL] Resources for the full plan; the smallest slice that could refute the idea first.

## Expected artifacts and reproduction

[TO FILL] Run directory, manifest, raw artifacts, report; the recompute command and tolerances.

## Stop rules and failure branches

[TO FILL] When to stop; what happens on missing resources, interruption or an invalid result.

## User decisions

| Date | Decision | Words or source |
| --- | --- | --- |
| [TO FILL] | [TO FILL] | [TO FILL] |
""",
        "tasks.md": """## 1. Preflight

- [ ] 1.1 [TO FILL] a check a command, test or integrity script can verify

## 2. Run

- [ ] 2.1 [TO FILL]

## 3. Review

- [ ] 3.1 Recompute the primary metrics from raw artifacts; record the command, input digests and differences
""",
        "spec.md": """## ADDED Requirements

### Requirement: [TO FILL] one verifiable protocol requirement
The protocol SHALL [TO FILL].

#### Scenario: [TO FILL] scenario name
- **WHEN** [TO FILL] condition
- **THEN** [TO FILL] observable outcome
""",
        "marker": "[TO FILL]",
        "next": "Fill the four files, run check, then the project's check command. Registration is not permission to run.",
    },
}
assert {TEMPLATES[language]["marker"] for language in TEMPLATES} == set(SLOT_MARKERS)  # the check must know every marker


def check(change_dir: Path) -> list[str]:
    label = change_dir.name
    errors = [f"{label}: missing {path.relative_to(change_dir).as_posix()}"
              for path in (change_dir / "proposal.md", change_dir / "design.md", change_dir / "tasks.md")
              if not path.is_file() or not path.stat().st_size]
    if not list((change_dir / "specs").glob("*/spec.md")):
        errors.append(f"{label}: missing specs/<capability>/spec.md")
    return errors + structure_errors(change_dir, label)


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    commands = cli.add_subparsers(dest="action", required=True)
    new = commands.add_parser("new", help="scaffold a registration from templates")
    new.add_argument("change")
    new.add_argument("--capability", help="spec folder name; defaults to the change id")
    for name, text in (("check", "structural check of a registration"), ("digest", "print the protocol freeze hash")):
        commands.add_parser(name, help=text).add_argument("change")
    args = cli.parse_args()
    root = args.root.resolve()
    change_dir = root / "openspec/changes" / args.change
    if not SLUG.fullmatch(args.change):
        print("ERROR: the change id must be lowercase words joined by hyphens", file=sys.stderr)
        return 2
    if args.action == "new":
        if change_dir.exists():
            print(f"ERROR: {change_dir.relative_to(root)} already exists; a change id is never reused", file=sys.stderr)
            return 1
        capability = args.capability or args.change
        if not SLUG.fullmatch(capability):
            print("ERROR: the capability name must be lowercase words joined by hyphens", file=sys.stderr)
            return 2
        language = load_profile(root).get("language")
        template = TEMPLATES[language if language in TEMPLATES else "zh"]
        (change_dir / "specs" / capability).mkdir(parents=True)
        (change_dir / ".openspec.yaml").write_text(f"schema: spec-driven\ncreated: {dt.date.today().isoformat()}\n", encoding="utf-8")
        for name in ("proposal.md", "design.md", "tasks.md"):
            (change_dir / name).write_text(template[name].replace("{capability}", capability), encoding="utf-8")
        (change_dir / "specs" / capability / "spec.md").write_text(template["spec.md"], encoding="utf-8")
        print(f"created {change_dir.relative_to(root)}/")
        print(template["next"])
        return 0
    if not change_dir.is_dir():
        print(f"ERROR: no registration at {change_dir.relative_to(root)}", file=sys.stderr)
        return 1
    if args.action == "digest":
        print(protocol_digest(change_dir))
        return 0
    errors = check(change_dir)
    for error in errors:
        print(f"ERROR: {error}")
    if not errors:
        print(f"{args.change}: structure OK")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
