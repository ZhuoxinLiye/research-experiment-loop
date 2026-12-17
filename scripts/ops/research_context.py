#!/usr/bin/env python3
"""Read a bounded handoff from the existing research owners, or locate historical evidence.

  research_context.py                  the session brief: profile, focus, last verified progress, next action,
                                       then whatever was left undone (checked afresh every time)
  research_context.py --pending        only what is left undone; exit status 1 when there is anything
  research_context.py --plans          one line per plan in the live index
  research_context.py --experiment ID  the brief for another plan, live or archived
  research_context.py --history WORD   where a keyword occurs in decisions, claims, results and past runs

Reads only. --pending is the command to call from anything that runs without an agent's memory:
a Git hook, a scheduler, a CI job, or the end-of-work step of whichever agent is in use.
"""
import argparse
from collections import Counter
from itertools import islice, zip_longest
import json
from pathlib import Path
import sys
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_research_docs import archive_records, check, housekeeping  # noqa: E402
from research_profile import load_profile, summary_lines  # noqa: E402
import research_state  # noqa: E402
from research_run_support import process_state  # noqa: E402
from validate_research_loop import load_mapping, reference, unset  # noqa: E402


TEXT = {
    "zh": dict(no_plan="当前无活动计划", plan="计划", archived_plan="历史计划", protocol="协议",
               authorization="原授权范围", not_authorized="执行授权  未记录为已授权", run="运行",
               updated="记录更新时间", verified="最近核验", next_then="当时的下一步", evidence="证据",
               many_runs="已索引 {n} 条运行；逐条见 {path}", blocked="阻塞", next="下一步", findings="结果",
               resume="恢复", no_unique_plan="找不到唯一计划 {eid}",
               primary_mismatch="CURRENT / ACTIVE_PLAN / PROGRESS 的主实验不一致",
               primary_run_missing="主运行索引缺失或不唯一", manifest_conflict="{run}: {key} 与 manifest 冲突",
               front_conflict="首页状态与主运行冲突", no_match="在已检索的记录中没有匹配",
               not_initialized="尚未建立科研状态文档：用 research-init 技能初始化（scripts/ops/research_init.py）",
               unreadable="无法读取科研记录：",
               attention="需要处理（{n} 项）", nothing="需要处理  无",
               more="… 另有 {n} 项，完整清单：{python} scripts/ops/research_context.py --pending",
               error="校验不通过：{error}", errors_more="另有 {n} 条校验错误，全部见：{python} scripts/ops/check_research_docs.py",
               sync_hint="（由脚本推导的字段先用 {python} scripts/ops/research_state.py sync 修复，再看剩下的）",
               stale="运行 {run} 记录为 running，但进程 {pid} 已不在本机：看 {log}，再用 research_run_support.py checkpoint 记为 completed、interrupted 或 invalid",
               elsewhere="运行 {run} 记录在主机 {host} 上运行，本机无法核对进程是否还在",
               review="计划 {id} 的运行都已结束（{runs}），计划仍记为 active：还没复核的先按 research-experiment-review 复核，然后运行 research_state.py complete",
               unindexed="{path} 属于活动计划 {change}，却不在运行索引：用 research_run_support.py checkpoint 补记",
               finished="{n} 个已结束的计划仍在活动索引（{ids}）：对齐主张和方向后运行 research_state.py archive",
               long="{page} 的正文有 {kb} kB，超过 {budget} kB：先运行 research_state.py rotate {name} 把旧正文移入历史快照，再只写现在成立的内容",
               no_plans="活动索引中没有计划", authorized="已授权", unauthorized="未授权", runs="运行 {n}（{summary}）", no_runs="无运行",
               literature="文献依据", direction="方向的文献依据", skipped="未核查（用户决定跳过：{ref}）", same="沿用 {ref} 的方向",
               no_basis="尚无记录；提出或改变方向时先查文献，结论在此之前只算初步看法"),
    "en": dict(no_plan="No active plan", plan="plan", archived_plan="archived plan", protocol="protocol",
               authorization="authorized by", not_authorized="execution  not recorded as authorized", run="run",
               updated="record updated", verified="last verified", next_then="next step at the time", evidence="evidence",
               many_runs="{n} runs indexed; see {path}", blocked="blocked by", next="next", findings="findings",
               resume="resume from", no_unique_plan="no unique plan {eid}",
               primary_mismatch="CURRENT / ACTIVE_PLAN / PROGRESS disagree on the primary experiment",
               primary_run_missing="the primary run is missing from the index or not unique",
               manifest_conflict="{run}: {key} differs from the manifest",
               front_conflict="the summary status differs from the primary run", no_match="no match in the searched records",
               not_initialized="No research state documents yet: initialize with the research-init skill (scripts/ops/research_init.py)",
               unreadable="cannot read the research records: ",
               attention="needs attention ({n})", nothing="needs attention  nothing",
               more="… {n} more; the full list: {python} scripts/ops/research_context.py --pending",
               error="the document check fails: {error}", errors_more="{n} more check errors; all of them: {python} scripts/ops/check_research_docs.py",
               sync_hint="(repair the derived fields first with {python} scripts/ops/research_state.py sync, then look at what is left)",
               stale="run {run} is recorded as running, but process {pid} is gone from this machine: read {log}, then record it as completed, interrupted or invalid with research_run_support.py checkpoint",
               elsewhere="run {run} is recorded as running on host {host}; its process cannot be checked from here",
               review="every run of plan {id} has ended ({runs}) and the plan is still recorded as active: review it per research-experiment-review if that is not done, then research_state.py complete",
               unindexed="{path} belongs to the live plan {change} but is not in the run index: record it with research_run_support.py checkpoint",
               finished="{n} finished plan(s) are still in the live index ({ids}): once claims and direction are reconciled, research_state.py archive",
               long="{page} has {kb} kB of prose, over its {budget} kB budget: move the old text aside with research_state.py rotate {name}, then write only what holds now",
               no_plans="no plan in the live index", authorized="authorized", unauthorized="not authorized", runs="{n} run(s) ({summary})", no_runs="no run",
               literature="literature basis", direction="literature basis of the direction", skipped="not checked (skipped by the user's decision: {ref})",
               same="continues the direction of {ref}",
               no_basis="none on record; survey before proposing or changing a direction, and treat conclusions until then as preliminary"),
}


def compact(value, limit=280):
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def basis(record, t):
    """What literature a plan or the direction page says it rests on; None when it says nothing."""
    if not unset(record.get("literature_ref")):
        return str(record["literature_ref"])
    if not unset(record.get("literature_skip_ref")):
        return t["skipped"].format(ref=record["literature_skip_ref"])
    if not unset(record.get("continues_direction_of")):
        return t["same"].format(ref=record["continues_direction_of"])
    return None


def direction_line(root, t):
    """One line on what the stated direction rests on, so it is in view whenever direction comes up."""
    front = load_mapping(root / "docs/research/DIRECTION.md", [])
    return f"{t['direction']}  {basis(front, t) or t['no_basis']}"


def brief(root, experiment=None, language="zh"):
    t = TEXT.get(language, TEXT["zh"])
    errors = []
    docs = root / "docs/research"
    current, index, progress = (load_mapping(docs / name, errors) for name in
                               ("CURRENT.md", "ACTIVE_PLAN.md", "PROGRESS.md"))
    if errors:
        raise ValueError("\n".join(errors))
    eid = experiment or index["primary_experiment"]
    if unset(eid) and not index["experiments"]:
        return [t["no_plan"], compact(current["current_next_action"])]
    plans = index["experiments"]
    runs = progress["runs"]
    archived = False
    if experiment and not any(p["experiment_id"] == eid for p in plans):
        archive = archive_records((docs / "ARCHIVE.md").read_text())
        plans = archive["experiments"]
        runs = archive["runs"] + progress.get("historical_runs", [])
        archived = True
    matches = [p for p in plans if p["experiment_id"] == eid]
    if len(matches) != 1:
        raise ValueError(t["no_unique_plan"].format(eid=eid))
    plan = matches[0]
    change = plan.get("openspec_change_id")
    primary = eid == index["primary_experiment"] and not archived
    if primary and (current.get("active_change") != change or progress.get("active_change") != change):
        raise ValueError(t["primary_mismatch"])
    lines = [f"{t['archived_plan'] if archived else t['plan']}  {eid}  ({plan['status']})",
             f"{t['protocol']}  {plan['plan_path']}"]
    if plan.get("execution_authorized") is True:
        lines.append(f"{t['authorization']}  {plan.get('execution_decision_ref', 'unknown')}")
    else:
        lines.append(t["not_authorized"])
    if basis(plan, t):
        lines.append(f"{t['literature']}  {basis(plan, t)}")
    applicable = [r for r in runs if not unset(change) and r.get("openspec_change_id") == change]
    if primary and not unset(progress.get("active_run")):
        applicable = [r for r in applicable if r["run_id"] == progress["active_run"]]
        if len(applicable) != 1:
            raise ValueError(t["primary_run_missing"])
    if len(applicable) == 1:
        r = applicable[0]
        path = reference(root, r.get("manifest_path"), "manifest", errors)
        manifest = load_mapping(path, errors, frontmatter=False) if path else {}
        for key in ("status", "run_id", "openspec_change_id"):
            if r.get(key) != manifest.get(key):
                errors.append(t["manifest_conflict"].format(run=r["run_id"], key=key))
        if primary and (progress["status"] != r["status"] or
                        (r["status"] == "blocked" and current["status"] != "blocked")):
            errors.append(t["front_conflict"])
        if errors:
            raise ValueError("\n".join(errors))
        lines += [f"{t['run']}  {r['run_id']}  ({manifest['status']})",
                  f"{t['updated']}  {manifest.get('last_updated') or manifest.get('last_updated_at') or 'unknown'}",
                  f"{t['verified']}  " + compact(manifest.get("last_verified_progress") or r.get("last_verified_progress") or "unknown")]
        if not primary:
            lines.append(f"{t['next_then']}  " + compact(manifest.get("next_action") or r.get("next_action") or "unknown"))
        lines.append(f"{t['evidence']}  {r['manifest_path']}")
    elif applicable:
        lines.append(t["many_runs"].format(n=len(applicable), path="docs/research/ARCHIVE.md" if archived else "docs/research/PROGRESS.md"))
    if primary:
        if not unset(current.get("blocked_by")):
            lines.append(f"{t['blocked']}  " + compact(current["blocked_by"]))
        lines.append(f"{t['next']}  " + compact(current["current_next_action"]))
    if not unset(plan.get("findings_path")):
        lines.append(f"{t['findings']}  " + plan["findings_path"])
    handoff = docs.parent / "handoffs" / (str(eid) + ".md")
    if handoff.is_file():
        lines.append(f"{t['resume']}  {handoff.relative_to(root)}")
    return lines


def attention(root):
    """What was left undone, found again each time so that no agent has to remember it.

    Facts only: the failed document checks, runs recorded as running whose process is gone, plans
    whose runs have all ended without a review, runs of live plans missing from the index, finished
    plans still in the live index, and pages whose prose has outgrown its budget.
    """
    items = [{"kind": "error", "error": error} for error in check(root, check_openspec=False)[0]]
    docs, scratch = root / "docs/research", []
    index, progress = (load_mapping(docs / name, scratch) for name in ("ACTIVE_PLAN.md", "PROGRESS.md"))
    plans = [plan for plan in index.get("experiments") or [] if isinstance(plan, dict)]
    runs = [run for run in progress.get("runs") or [] if isinstance(run, dict)]
    for run in runs:
        if run.get("status") != "running" or unset(run.get("manifest_path")):
            continue
        manifest = load_mapping(root / str(run["manifest_path"]), scratch, frontmatter=False)
        state = process_state(manifest) if manifest else "unknown"
        if state == "gone":
            items.append(dict(kind="stale", run=run.get("run_id"), pid=manifest.get("pid"),
                              log=manifest.get("log_path") or run["manifest_path"]))
        elif state == "elsewhere":
            items.append(dict(kind="elsewhere", run=run.get("run_id"), host=manifest.get("server_id")))
    for plan in plans:
        mine = [run for run in runs if not unset(plan.get("openspec_change_id"))
                and run.get("openspec_change_id") == plan.get("openspec_change_id")]
        if plan.get("status") == "active" and mine and all(run.get("status") in ("completed", "invalid") for run in mine):
            counts = Counter(str(run.get("status")) for run in mine)
            items.append(dict(kind="review", id=plan.get("experiment_id"),
                              runs=", ".join(f"{status} {count}" for status, count in sorted(counts.items()))))
    known = {run.get("run_id") for run in runs} | {run.get("run_id") for run in progress.get("historical_runs") or []
                                                   if isinstance(run, dict)}
    try:
        known |= {run.get("run_id") for run in archive_records((docs / "ARCHIVE.md").read_text(encoding="utf-8"))["runs"]}
    except (OSError, ValueError, yaml.YAMLError):
        pass  # the document check has already said so
    live = {plan.get("openspec_change_id") for plan in plans if not unset(plan.get("openspec_change_id"))}
    for path in sorted((root / "experiment_logs").glob("*/manifest.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("openspec_change_id") in live and data.get("run_id") not in known:
            items.append(dict(kind="unindexed", path=path.relative_to(root).as_posix(), change=data["openspec_change_id"]))
    for item in housekeeping(root):
        items.append(dict(item, n=len(item["ids"]), ids=", ".join(item["ids"][:5]) + (" …" if len(item["ids"]) > 5 else ""))
                     if item["kind"] == "finished" else dict(item, name=item["page"][:-3]))
    order = ("error", "stale", "review", "unindexed", "finished", "long", "elsewhere")
    return sorted(items, key=lambda item: order.index(item["kind"]))


def derived_fields_differ(root):
    """Whether `research_state.py sync` would change anything: only then is it worth suggesting."""
    try:
        return bool(research_state.derive(research_state.State(root).front))
    except (research_state.StateError, KeyError, TypeError, ValueError):
        return False


def attention_lines(items, t, python, brief=False, sync=False):
    """Numbered lines under a count. In the session brief the list is cut short and says where the rest is."""
    if not items:
        return [t["nothing"]]
    errors = [item for item in items if item["kind"] == "error"]
    others = [item for item in items if item["kind"] != "error"]
    keep_errors, keep_others = (3, 5) if brief else (len(errors), len(others))
    lines = [t[item["kind"]].format(**{**item, "error": compact(item.get("error"), 240)}) for item in errors[:keep_errors]]
    if len(errors) > keep_errors:
        lines.append(t["errors_more"].format(n=len(errors) - keep_errors, python=python))
    lines += [t[item["kind"]].format(**item) for item in others[:keep_others]]
    numbered = [t["attention"].format(n=len(items))] + [f"  {number}. {line}" for number, line in enumerate(lines, 1)]
    if errors and sync:
        numbered.append("  " + t["sync_hint"].format(python=python))
    if len(others) > keep_others:
        numbered.append("  " + t["more"].format(n=len(others) - keep_others, python=python))
    return numbered


def plan_lines(root, t):
    """One line per live plan, so the index itself rarely has to be opened."""
    errors = []
    index, progress = (load_mapping(root / "docs/research" / name, errors) for name in ("ACTIVE_PLAN.md", "PROGRESS.md"))
    if errors:
        raise ValueError("\n".join(errors))
    lines = []
    for plan in index.get("experiments") or []:
        mine = [run for run in progress.get("runs") or [] if not unset(plan.get("openspec_change_id"))
                and run.get("openspec_change_id") == plan.get("openspec_change_id")]
        counts = Counter(str(run.get("status")) for run in mine)
        lines.append("  ".join((
            ("*" if plan.get("experiment_id") == index.get("primary_experiment") else " ") + " " + str(plan.get("experiment_id")),
            f"({plan.get('status')})", t["authorized"] if plan.get("execution_authorized") is True else t["unauthorized"],
            t["runs"].format(n=len(mine), summary=", ".join(f"{status} {count}" for status, count in sorted(counts.items())))
            if mine else t["no_runs"])))
    return lines or [t["no_plans"]]


def history(root, term, limit):
    """Return one matching passage per source. Prefer decisions, then run evidence."""
    groups = [
        sorted((root / "docs/adr").glob("*.md"), reverse=True),
        [root / "docs/research/CLAIMS.md", root / "docs/research/DIRECTION.md"],
        sorted((root / "docs/research/history").glob("*.md"), reverse=True),
        sorted((root / "openspec/changes").rglob("result.md")),
        sorted((root / "experiment_logs").glob("*/*.md"), reverse=True),
    ]
    needle = term.casefold()

    def matches(paths):
        for path in paths:
            if path.is_file():
                with path.open(encoding="utf-8", errors="replace") as source:
                    for n, line in enumerate(source, 1):
                        if needle in line.casefold() or (n == 1 and needle in path.name.casefold()):
                            yield f"{path.relative_to(root)}:{n}  {compact(line, 150)}"
                            break

    def past_runs():
        archive_path = root / "docs/research/ARCHIVE.md"
        archive = archive_records(archive_path.read_text()) if archive_path.exists() else {}
        errors = []
        progress = load_mapping(root / "docs/research/PROGRESS.md", errors)
        if errors:
            raise ValueError("\n".join(errors))
        for row in archive.get("runs", []) + progress.get("historical_runs", []) + progress.get("runs", []):
            facts = [str(row.get(k, "")) for k in ("run_id", "openspec_change_id", "status", "last_verified_progress", "next_action")]
            if needle in " ".join(facts).casefold():
                yield f"{facts[0]} ({facts[2]})  {compact(facts[3], 150)}  {row.get('manifest_path', '')}"

    def legacy():
        path = root / "experiment_logs/experiment.md"
        if path.exists():
            with path.open(encoding="utf-8") as source:
                heading = ""
                seen = False
                for n, line in enumerate(source, 1):
                    if line.startswith("### "):
                        heading, seen = compact(line, 120), False
                    if heading and not seen and needle in line.casefold():
                        yield f"experiment_logs/experiment.md:{n}  {heading}  {compact(line, 120)}"
                        seen = True

    # Interleave decisions, raw records and legacy entries in bounded output.
    streams = [matches(group) for group in groups] + [past_runs(), legacy()]
    return list(islice((hit for row in zip_longest(*streams) for hit in row if hit), limit))



def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--experiment")
    modes.add_argument("--history", metavar="KEYWORD")
    modes.add_argument("--pending", action="store_true", help="only what is left undone; exit status 1 if anything is")
    modes.add_argument("--plans", action="store_true", help="one line per plan in the live index")
    cli.add_argument("--limit", type=int, default=8, help="maximum history search results")
    args = cli.parse_args()
    root = args.root.resolve()
    t, status = TEXT["zh"], 0
    try:
        profile = load_profile(root)
        t = TEXT.get(profile.get("language"), t)
        python = profile.get("python") or "python3"
        if args.history is not None:
            if not args.history.strip() or args.limit < 1:
                cli.error("history needs a keyword and positive limit")
            lines = history(root, args.history, args.limit) or [t["no_match"]]
        elif not (root / "docs/research/CURRENT.md").is_file():
            print(t["not_initialized"], file=sys.stderr)
            return 1
        elif args.plans:
            lines = plan_lines(root, t)
        elif args.pending:
            items = attention(root)
            lines, status = attention_lines(items, t, python, sync=derived_fields_differ(root)), int(bool(items))
        else:
            # Project settings first: they decide which commands and gates apply this session.
            lines = summary_lines(profile)
            try:
                lines += brief(root, args.experiment, profile.get("language"))
            except (KeyError, ValueError, TypeError) as exc:  # the pages disagree: say so, then say what else is open
                print(f"{t['unreadable']}{exc}", file=sys.stderr)
                status = 1
            if not args.experiment:
                if profile.get("literature_gate"):
                    lines.append(direction_line(root, t))
                lines += attention_lines(attention(root), t, python, brief=True, sync=derived_fields_differ(root))
        print("\n".join(lines))
    except (KeyError, OSError, ValueError, TypeError, yaml.YAMLError) as exc:
        print(f"{t['unreadable']}{exc}", file=sys.stderr)
        return 1
    return status


if __name__ == "__main__":
    sys.exit(main())
