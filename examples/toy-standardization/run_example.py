#!/usr/bin/env python3
"""Walk the whole research loop once on a toy experiment, in a fresh project.

  python3 examples/toy-standardization/run_example.py [--workdir DIR]

Creates a new Git repository (DIR must not exist or be empty; by default a new
temporary directory, kept so you can look around), installs the suite, and then
does what an agent following the skills would do, in order: initialize, design,
register, be refused when it tries to run too early, freeze, get the run
authorized, run, recompute independently, review, reconcile and archive.

Every state change goes through the same commands a real project uses: one
command per event (index, freeze, authorize, complete, archive), and the run is
started under the supervising helper, which records how it ended. The script
only plays the two roles that are normally a conversation: the user's decisions
(fixed below as the "example user") and the agent's prose on the front page.
CPU only, a few seconds. Needs git, Python 3.10+ and PyYAML.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SUITE = HERE.parents[1]
CHANGE = "toy-standardization"
CONFIG = {
    "data_revision": "synthetic-v1: generated from seeds by make_split in src/toy_experiment.py",
    "seed": 0, "seeds": list(range(20)), "n_train": 200, "n_test": 500, "shift": 1.5,
    "noise_std": {"anisotropic": 10.0, "isotropic": 1.0},
    "bootstrap_resamples": 2000, "bootstrap_seed": 12345, "threshold": 0.02,
}


class Project:
    def __init__(self, root: Path, today: str):
        self.root, self.today = root, today
        self.run = f"experiment_logs/{today.replace('-', '')}_toy_standardization"

    def sh(self, *command, expect: int = 0) -> str:
        done = subprocess.run([str(part) for part in command], cwd=self.root, capture_output=True, text=True)
        output = (done.stdout + done.stderr).strip()
        if done.returncode != expect:
            raise SystemExit(f"\nunexpected exit status {done.returncode} (wanted {expect}) from: {' '.join(map(str, command))}\n{output}")
        return output

    def py(self, script: str, *args, expect: int = 0) -> str:
        return self.sh(sys.executable, script, *args, expect=expect)

    def git(self, *args) -> str:
        return self.sh("git", "-c", "user.name=Example", "-c", "user.email=example@localhost", *args)

    def page(self, name: str, fields: dict, body: str) -> None:
        text = "---\n" + yaml.safe_dump(fields, allow_unicode=True, sort_keys=False) + "---\n" + body
        (self.root / "docs/research" / f"{name}.md").write_text(text, encoding="utf-8")

    def frontmatter(self, name: str) -> dict:
        return yaml.safe_load((self.root / "docs/research" / f"{name}.md").read_text(encoding="utf-8").split("---")[1])

    def check(self) -> None:
        note(self.py("scripts/ops/check_research_docs.py").splitlines()[-1])

    def state(self, *args, expect: int = 0) -> str:
        """One event, one command. It writes the record that owns the fact, derives the fields that repeat it
        on the other pages, re-checks the documents, and puts everything back if the check fails."""
        return self.py("scripts/ops/research_state.py", *args, expect=expect)

    def say(self, verdict: str) -> None:
        """The agent's prose on the front page: what holds now, replacing what was there. The fields above it are the scripts'."""
        path = self.root / "docs/research/CURRENT.md"
        head = re.match(r"\A---\n.*?\n---\n", path.read_text(encoding="utf-8"), re.S).group(0)
        path.write_text(head + f"\n# 当前状态\n\n{verdict}\n\n## 事实源\n\n- [方向](DIRECTION.md)、[计划索引](ACTIVE_PLAN.md)、"
                        "[运行索引](PROGRESS.md)、[主张](CLAIMS.md)、[归档](ARCHIVE.md)、[项目配置](PROFILE.md)\n", encoding="utf-8")


def step(title: str) -> None:
    print(f"\n== {title}")


def note(text: str) -> None:
    for line in text.splitlines():
        print("   " + line)


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--workdir", type=Path, help="where to create the example project (must not exist or be empty)")
    args = cli.parse_args()
    root = (args.workdir or Path(tempfile.mkdtemp(prefix="research-loop-example-"))).expanduser().resolve()
    if root.exists() and any(root.iterdir()):
        cli.error(f"{root} is not empty")
    root.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    p = Project(root, today)
    decisions = "docs/research/decisions/toy-standardization.md"
    plan_dir = f"openspec/changes/{CHANGE}"

    step("1. 安装：把技能和脚本装进一个新仓库")
    p.sh("git", "init", "-q")
    installed = p.sh(sys.executable, SUITE / "install.py", "--target", root).splitlines()
    note(next(line for line in installed if line.startswith("files:")) + f"；{sum(line.startswith('linked') for line in installed)} 个技能已链接到 .claude/skills")

    step("2. 初始化：检测事实，记录用户的决定，自检")
    detected = json.loads(p.py("scripts/ops/research_init.py", "detect"))
    note(f"检测到：openspec CLI {'已安装' if detected['tools']['openspec'] else '未安装'}；推荐模式 {detected['recommended']['mode']}")
    answers = {
        "mode": "new", "registration": "plain", "language": "zh",
        "compute": "单个 CPU 核即可，不需要 GPU",
        "default_budget": "每次授权不超过 1 个 CPU 分钟",
        "research_question": "最近质心分类器在什么条件下需要先标准化特征？",
        "decisions": {
            "mode": f"示例用户 {today}：新项目，从头开始。",
            "registration": f"示例用户 {today}：先用轻量登记，不装别的工具。",
            "language": f"示例用户 {today}：文档用中文。",
            "compute": f"示例用户 {today}：就在这台机器上跑，用不到显卡。",
            "execution_authorization": f"示例用户 {today}：每次运行都要先问我。",
            "default_budget": f"示例用户 {today}：一次别超过一分钟。",
            "independent_review": f"示例用户 {today}：按推荐的来，用单独的脚本从原始结果重算。",
            "literature_gate": f"示例用户 {today}：保留，方向变了要先查文献。",
        },
    }
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as handle:
        yaml.safe_dump(answers, handle, allow_unicode=True)
    note(p.py("scripts/ops/research_init.py", "apply", "--answers", handle.name))
    Path(handle.name).unlink()
    note(p.py("scripts/ops/research_init.py", "selfcheck"))
    p.git("add", "-A")
    p.git("commit", "-qm", "Install the research skills and initialize the project")

    step("3. 设计并登记：用户说“先设计，不要跑”")
    shutil.copytree(HERE / "project/src", root / "src")
    (root / "configs").mkdir()
    (root / "configs/toy-standardization.json").write_text(json.dumps(CONFIG, indent=2) + "\n", encoding="utf-8")
    p.py("scripts/ops/research_register.py", "new", CHANGE, "--capability", "protocol")
    unfilled = p.py("scripts/ops/research_register.py", "check", CHANGE, expect=1)
    note(f"刚生成的模板不能通过检查（{len(unfilled.splitlines())} 条问题，都是未填的占位）")
    for source in sorted((HERE / "protocol").rglob("*.md")):
        target = root / plan_dir / source.relative_to(HERE / "protocol")
        target.write_text(source.read_text(encoding="utf-8").replace("{{DATE}}", today), encoding="utf-8")
    note(p.py("scripts/ops/research_register.py", "check", CHANGE))
    note(p.state("add", CHANGE, "--next", "等待用户确认设计"))
    p.say("协议已登记，尚未确认，也没有执行授权。")
    p.check()
    launch = ("scripts/ops/research_run_support.py", "init", "--run", p.run, "--change", CHANGE,
              "--config", "configs/toy-standardization.json", "--source", "src/toy_experiment.py", "--source", "src/recompute.py",
              "--", "python3", "src/toy_experiment.py", "--run", p.run)
    note("此时尝试启动运行 → " + p.py(*launch, expect=1))

    step("4. 冻结：用户确认设计，并说明这份设计的文献依据")
    (root / "docs/research/decisions").mkdir()
    (root / decisions).write_text(
        f"# 用户决定：{CHANGE}\n\n## 设计确认\n\n- 日期：{today}\n- 示例用户原话：“设计可以，就按这个来。阈值 0.02，二十个种子。”\n"
        f"- 范围：确认 `{plan_dir}/` 中的 proposal、design 和 specs；不包含执行授权。\n"
        f"\n## 跳过文献检索\n\n- 日期：{today}\n- 示例用户原话：“这是演示流程用的示例，不作为研究结论，不查文献。”\n"
        "- 范围：只对这个示例实验；设计的“先例”一节已标“文献未核查”。\n", encoding="utf-8")
    freeze = ("freeze", CHANGE, "--decision", decisions + "#设计确认")
    note("冻结时不说明文献依据 → " + p.state(*freeze, expect=1).splitlines()[0])
    note(p.state(*freeze, "--literature-skipped", decisions + "#跳过文献检索", "--next", "等待用户授权执行"))
    p.say("协议已冻结；尚无执行授权。")
    p.check()
    digest = p.frontmatter("ACTIVE_PLAN")["experiments"][0]["protocol_sha256"]
    design = root / plan_dir / "design.md"
    original = design.read_text(encoding="utf-8")
    design.write_text(original.replace("阈值 0.02 在看到数据之前确定", "阈值 0.01 在看到数据之前确定"), encoding="utf-8")
    caught = p.py("scripts/ops/check_research_docs.py", expect=1)
    note("冻结后改阈值 → " + next(line for line in caught.splitlines() if "hash mismatch" in line))
    design.write_text(original, encoding="utf-8")
    note("冻结了但没有授权，尝试启动运行 → " + p.py(*launch, expect=1))

    step("5. 授权：用户同意执行")
    with (root / decisions).open("a", encoding="utf-8") as out:
        out.write(f"\n## 执行授权\n\n- 日期：{today}\n- 示例用户原话：“可以跑，就跑这一次，别超过一分钟。”\n"
                  "- 范围：按冻结协议做一次试跑和一次完整运行；不包含增加种子或改变数据设置。\n")
    note(p.state("authorize", CHANGE, "--decision", decisions + "#执行授权", "--next", "创建运行身份并做试跑"))
    p.say("协议已冻结，用户已授权一次完整运行。")
    p.check()
    p.git("add", "-A")
    p.git("commit", "-qm", f"Register and freeze {CHANGE}")

    step("6. 运行：先建立身份，再试跑，再由看管命令启动完整运行")
    note(p.py(*launch))
    note(p.py("src/toy_experiment.py", "--run", p.run, "--preflight") or "试跑通过：行数、键和配对关系成立")
    # The helper records the process before it starts and how it ended, then re-checks the documents:
    # nothing here depends on an agent still being in the conversation when the run finishes.
    note(p.py("scripts/ops/research_run_support.py", "exec", "--run", p.run))
    summary = json.loads((root / p.run / "summary.json").read_text(encoding="utf-8"))
    note(f"运行结束：{summary['rows']} 行原始产物；计划为 {p.frontmatter('ACTIVE_PLAN')['status']}，"
         f"运行索引为 {p.frontmatter('PROGRESS')['status']}，都由脚本写入")
    note("下一个会话开头会看到 → " + p.py("scripts/ops/research_context.py", "--pending", expect=1).splitlines()[-1].strip())
    p.check()

    step("7. 独立重算（R1）：只读原始产物，不导入运行脚本")
    note(p.py("src/recompute.py", "--run", p.run))
    recomputed = json.loads((root / p.run / "reproducibility.json").read_text(encoding="utf-8"))
    main_setting, control = summary["settings"]["anisotropic"], summary["settings"]["isotropic"]
    manifest = json.loads((root / p.run / "manifest.json").read_text(encoding="utf-8"))
    (root / p.run / "reproducibility.md").write_text(
        f"# 复现记录：{CHANGE}\n\n- 等级与结果：R1（从原始产物独立重算），{recomputed['result']}\n"
        f"- 命令：`{recomputed['command']}`\n- 输入：`predictions.jsonl`，{recomputed['input']['rows']} 行，sha256 `{recomputed['input']['sha256']}`\n"
        "- 容差（冻结于协议）：行数、键和配对关系完全一致；浮点指标绝对差不超过 1e-12\n"
        f"- 实际最大绝对差：{recomputed['largest_absolute_difference']:.3g}\n"
        f"- 检查项：{sum(c['passed'] for c in recomputed['checks'])}/{len(recomputed['checks'])} 通过，逐项见 `reproducibility.json`\n"
        "- 没有做的：没有抽样重放（R2），也没有在另一台机器上独立重跑（R3）\n", encoding="utf-8")

    step("8. 复核与对齐：写报告，更新主张和当前状态")
    if control["ci_low"] <= 0 <= control["ci_high"]:
        control_note = "对照中的差值区间包含 0，没有观察到标准化在尺度一致时的影响。"
    else:
        control_note = (f"对照中的差值均值为 {control['mean_difference']:.4f}，绝对值小于预注册的 0.02，但它的 95% 区间不包含 0："
                        "尺度一致时标准化可能有一个很小的影响。协议只判定绝对值是否小于 0.02，这不改变判决，但如实记录在这里。")
    branch = {"supported": "支持", "bounded": "有界", "refuted": "否定", "inconclusive": "不确定"}[summary["verdict"]]
    (root / p.run / "report.md").write_text(f"""# 实验简报：{CHANGE}

- 状态：completed
- 登记：`{plan_dir}/`（协议 sha256 `{digest[:12]}…`）
- run：`{manifest['run_id']}`；commit `{manifest['git_commit'][:12]}`；配置 sha256 `{manifest['config_hash'][:12]}…`；数据由种子生成

## 一句话判决

预注册的主判决为“{branch}”（{summary['verdict']}）：在尺度不一致的合成数据上，标准化使最近质心分类器的测试准确率提高，区间下界高于 0.02；在尺度一致的对照上，差值的绝对值小于 0.02。

## Observed

- 尺度不一致（20 个种子）：原始 {main_setting['mean_raw']:.4f}，标准化 {main_setting['mean_standardized']:.4f}，配对差值均值 {main_setting['mean_difference']:.4f}，95% 自助区间 [{main_setting['ci_low']:.4f}, {main_setting['ci_high']:.4f}]。证据：`summary.json`、`predictions.jsonl`。
- 尺度一致（20 个种子）：原始 {control['mean_raw']:.4f}，标准化 {control['mean_standardized']:.4f}，配对差值均值 {control['mean_difference']:.4f}，95% 自助区间 [{control['ci_low']:.4f}, {control['ci_high']:.4f}]。
- 单个种子的差值范围：尺度不一致 {min(main_setting['differences']):.3f} 到 {max(main_setting['differences']):.3f}；尺度一致 {min(control['differences']):.3f} 到 {max(control['differences']):.3f}。

## Inferred

- 增益与“一个无信息特征的方差远大于其余特征”同时出现，在尺度一致时没有达到阈值，这与“增益来自尺度不一致”的解释相符。本实验只比较了两种设置，没有改变方差比的大小，因此不能给出增益随方差比变化的关系。
- {control_note}

## Reproducibility review

- 完整性：80 行，键唯一，同一种子两种条件的标签相同；试跑和完整运行的检查均通过。
- 语义：标准化的均值和标准差只来自训练集（`fit_standardizer(train)`）；判定分支与协议表格一致。
- 可复现性：运行身份、配置、源码快照和环境记录见 `manifest.json`。
- 复现等级/判定：R1；{recomputed['result']}。
- 重算证据：`{recomputed['command']}`，最大绝对差 {recomputed['largest_absolute_difference']:.3g}，见 `reproducibility.md`。
- 限制：合成数据，单一分类器，5 个特征；没有做 R2 或 R3。文献未核查（用户决定跳过，见协议“先例”一节）。

## 对方向的影响

- retain：主张 C-{today.replace('-', '')}-01 按“本合成设置”的范围记入主张表。
- 不能写的过度主张：不能说“基于距离的方法都应先标准化”，也不能推广到真实数据集。

## Planned

- 唯一下一决策：由用户决定是否值得登记一个改变方差比的后续实验。
""", encoding="utf-8")
    for line in ("1.1", "1.2", "2.1", "3.1", "3.2", "3.3"):
        tasks = root / plan_dir / "tasks.md"
        tasks.write_text(tasks.read_text(encoding="utf-8").replace(f"- [ ] {line} ", f"- [x] {line} "), encoding="utf-8")
    p.py("scripts/ops/research_run_support.py", "checkpoint", "--run", p.run, "--status", "completed",
         "--progress", "20/20 seeds; 80 rows; R1 recompute passed", "--next", "用户读过报告后归档",
         "--field", "reproducibility_level=R1", "--field", f"reproducibility_path={p.run}/reproducibility.md")
    note(p.state("complete", CHANGE, "--findings", f"{p.run}/report.md", "--reproducibility", f"{p.run}/reproducibility.md",
                 "--level", "R1", "--next", "向用户汇报结果，由用户决定是否做后续实验"))
    p.say(f"运行完成并通过独立重算；预注册判决：{branch}。")
    claim = {"claim_id": f"C-{today.replace('-', '')}-01", "claim_type": "observation",
             "statement": "在一个无信息特征的标准差为其余特征 10 倍的合成二分类数据上，标准化使最近质心分类器的测试准确率提高 0.02 以上；所有特征方差相同时，差值的绝对值小于 0.02。",
             "status": summary["verdict"], "evidence": [f"{p.run}/report.md", f"{p.run}/predictions.jsonl"],
             "scope": "合成高斯数据，5 个特征，200 个训练样本，20 个种子，最近质心分类器",
             "forbidden_overclaim": "不能推广到真实数据集、其他分类器或其他方差比；文献未核查，不作新颖性表述",
             "related_adr": "none", "last_verified": today}
    p.page("CLAIMS", {"last_updated": today},
           "\n# 主张\n\n```yaml\n" + yaml.safe_dump(claim, allow_unicode=True, sort_keys=False) + "```\n")
    assert summary["verdict"] == recomputed["branch"]
    p.check()

    step("9. 归档：条目原样移入归档，当前状态回到“无活动计划”")
    next_action = "由用户决定是否登记改变方差比的后续实验"
    note(p.state("archive", CHANGE, "--next", next_action))
    p.say(f"当前没有活动计划。最近完成：`{CHANGE}`（{branch}），见[归档](ARCHIVE.md)和[主张](CLAIMS.md)。")
    p.check()
    note(p.py("scripts/ops/research_context.py", "--experiment", CHANGE))
    note("收尾检查 → " + p.py("scripts/ops/research_context.py", "--pending"))
    p.git("add", "-A")
    p.git("commit", "-qm", f"Complete and archive {CHANGE}")

    print(f"\n完成。示例项目在：{root}")
    print("值得看的文件：docs/research/PROFILE.md、docs/research/ARCHIVE.md、docs/research/CLAIMS.md、"
          f"{plan_dir}/design.md、{p.run}/report.md、{p.run}/manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
