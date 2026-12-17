#!/usr/bin/env python3
"""Maintain experiment_logs/experiment.md, one entry per run directory.

Run it after an agent or a job writes result artifacts under experiment_logs/:

  python3 scripts/hooks/experiment_log_hook.py --from-hook [--agent claude|codex|...]
  python3 scripts/hooks/experiment_log_hook.py --backfill
  python3 scripts/hooks/experiment_log_hook.py --watch --interval 5

Each immediate child of experiment_logs/ is one entry. The entry records when it
was first seen, which agent and conversation produced it, what the manifest says
about the run and where the evidence is. The index is a locator, never a result:
scientific conclusions stay in the run report and the review.

The hook never renames, moves or deletes anything. If the index cannot be
written, the pending entry and the traceback go to experiment_logs/unloaded/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time
import traceback
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
EXP_ROOT = ROOT / "experiment_logs"
EXP_MD = EXP_ROOT / "experiment.md"
UNLOADED = EXP_ROOT / "unloaded"
STATE_PATH = EXP_ROOT / ".experiment_index.json"

IGNORE_NAMES = {"experiment.md", "README.md", "SUMMARY.md", ".gitbook.yaml", ".experiment_index.json", "unloaded"}
START_MARKER = "<!-- experiment-log-hook:start -->"
END_MARKER = "<!-- experiment-log-hook:end -->"
ENTRY_PATTERN = re.compile(
    r"(?ms)^### [^\n]*\n<!-- exp-entry:(.*?) -->\n.*?"
    r"(?=^### |^<!-- experiment-log-hook:end -->|\Z)"
)
DATE_RE = re.compile(r"(20\d{6})")
# The session that first recorded an entry keeps its provenance when the entry is refreshed.
PROVENANCE_PREFIXES = ("- **记录时间**:", "- **实验缘由/对话记录**:")
MANIFEST_NAMES = ("manifest.json", "manifest.yaml", "manifest.yml")
SUMMARY_NAMES = ("report.md", "summary.md", "summary.txt", "summary.json", "README.md")


def now_stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


def rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def load_state() -> Dict[str, Any]:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"experiments": {}}
    return {"experiments": {}}


def save_state(state: Dict[str, Any]) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def ensure_files() -> None:
    EXP_ROOT.mkdir(exist_ok=True)
    UNLOADED.mkdir(exist_ok=True)
    if not EXP_MD.exists():
        EXP_MD.write_text(
            "# Experiment log index\n\n"
            "This file is maintained by `scripts/hooks/experiment_log_hook.py`.\n"
            "Each entry locates one top-level item under `experiment_logs/`.\n\n"
            f"{START_MARKER}\n\n"
            f"{END_MARKER}\n",
            encoding="utf-8",
        )


def canonicalize_managed_text(text: str) -> str:
    """Collapse duplicate managed sections and duplicate experiment entries.

    The hook owns all text between its markers. Keeping only the last copy of an
    entry makes interrupted or previously duplicated appends recoverable without
    touching text outside the managed section.
    """
    first_start = text.find(START_MARKER)
    if first_start < 0:
        prefix = text.rstrip() + "\n\n"
        managed = ""
        suffix = "\n"
    else:
        prefix = text[:first_start].rstrip() + "\n\n"
        after_start = text[first_start + len(START_MARKER):]
        last_end = after_start.rfind(END_MARKER)
        if last_end < 0:
            managed = after_start
            suffix = "\n"
        else:
            managed = after_start[:last_end]
            suffix = after_start[last_end + len(END_MARKER):]

    entries: Dict[str, str] = {}
    for match in ENTRY_PATTERN.finditer(managed):
        entries[match.group(1)] = match.group(0).strip()
    ordered = sorted(entries.values(), key=lambda block: block.splitlines()[0])
    body = "\n\n".join(ordered)
    managed_section = START_MARKER + "\n"
    if body:
        managed_section += "\n" + body + "\n\n"
    managed_section += END_MARKER
    return prefix + managed_section + suffix


def repair_markdown_index() -> None:
    ensure_files()
    text = EXP_MD.read_text(encoding="utf-8")
    repaired = canonicalize_managed_text(text)
    if repaired != text:
        EXP_MD.write_text(repaired, encoding="utf-8")


def read_hook_stdin() -> Dict[str, Any]:
    try:
        if select.select([sys.stdin], [], [], 0.0)[0]:
            data = sys.stdin.read()
            if data.strip():
                return json.loads(data)
    except (OSError, ValueError):
        pass
    return {}


def list_experiment_roots() -> List[Path]:
    return sorted((p for p in EXP_ROOT.iterdir() if p.name not in IGNORE_NAMES and not p.name.startswith(".")),
                  key=lambda p: p.name)


def safe_iter_files(path: Path, max_files: int = 20000) -> Iterable[Path]:
    if path.is_file():
        yield path
        return
    for count, item in enumerate(f for f in path.rglob("*") if f.is_file()):
        if count >= max_files:
            break
        yield item


def signature(path: Path) -> Dict[str, Any]:
    latest, total_size, n_files = path.stat().st_mtime_ns, 0, 0
    digest = hashlib.sha1()
    for item in safe_iter_files(path):
        try:
            stat = item.stat()
        except FileNotFoundError:
            continue
        n_files += 1
        total_size += stat.st_size
        latest = max(latest, stat.st_mtime_ns)
        name = item.name if path.is_file() else item.relative_to(path).as_posix()
        digest.update(f"{name}:{stat.st_mtime_ns}:{stat.st_size}\n".encode())
    return {"latest_mtime_ns": latest, "n_files": n_files, "total_size": total_size, "sha1": digest.hexdigest()}


def entry_date(path: Path) -> Tuple[str, str]:
    match = DATE_RE.search(path.name)
    if match:
        return match.group(1), "name"
    return dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y%m%d"), "mtime"


def read_manifest(path: Path) -> Tuple[str, Dict[str, Any]]:
    if not path.is_dir():
        return "", {}
    for name in MANIFEST_NAMES:
        candidate = path / name
        if candidate.is_file():
            try:
                text = candidate.read_text(encoding="utf-8")
                if name.endswith(".json"):
                    data = json.loads(text)
                else:
                    import yaml
                    data = yaml.safe_load(text)
                if isinstance(data, dict):
                    return rel(candidate), data
            except Exception:  # an unreadable manifest is reported as absent, not fatal
                continue
    return "", {}


def summary_excerpt(path: Path, max_lines: int = 6) -> Tuple[str, List[str]]:
    candidates = [path / name for name in SUMMARY_NAMES] if path.is_dir() else [path]
    for candidate in candidates:
        if candidate.is_file() and candidate.suffix in {".md", ".txt", ".json"}:
            try:
                lines = [ln.strip() for ln in candidate.read_text(encoding="utf-8", errors="replace")[:6000].splitlines()]
            except OSError:
                continue
            kept = [ln[:300] for ln in lines if ln and not ln.startswith(("---", "```"))][:max_lines]
            if kept:
                return rel(candidate), kept
    return "", []


def code_changes() -> List[str]:
    try:
        # --no-optional-locks: a status killed by the timeout must not leave .git/index.lock behind
        done = subprocess.run(["git", "--no-optional-locks", "status", "--short"], cwd=ROOT, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return []
    return [ln.strip() for ln in done.stdout.splitlines() if not ln[3:].startswith("experiment_logs/")][:8]


def codex_conversation_ref() -> str:
    """Best-effort Codex locator: the thread id plus the local history files that hold it."""
    thread_id = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    if not thread_id:
        return ""
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
    refs = [f"~/.codex/{name}" for name in ("history.jsonl", "session_index.jsonl") if (home / name).exists()]
    return f"{', '.join(refs)} (CODEX_THREAD_ID={thread_id})" if refs else f"CODEX_THREAD_ID={thread_id}"


def conversation_ref(hook_event: Dict[str, Any], agent: str = "", backfill: bool = False) -> str:
    # Claude Code passes transcript_path on stdin; other clients may export a path.
    candidates = [hook_event.get("transcript_path"), hook_event.get("conversation_path"),
                  os.environ.get("CLAUDE_TRANSCRIPT_PATH"), os.environ.get("CODEX_TRANSCRIPT_PATH"),
                  os.environ.get("AGENT_TRANSCRIPT_PATH")]
    for candidate in candidates:
        if candidate:
            return str(candidate)
    if not backfill and "codex" in agent.lower():
        ref = codex_conversation_ref()
        if ref:
            return ref
    return "未能定位当时的对话记录；该条为后补或自动扫描生成。"


def build_entry(path: Path, agent: str, hook_event: Dict[str, Any], backfill: bool = False) -> Tuple[str, Dict[str, Any]]:
    date, date_source = entry_date(path)
    manifest_file, manifest = read_manifest(path)
    summary_file, excerpt = summary_excerpt(path)
    sig = signature(path)
    generated_at = dt.datetime.now().isoformat(timespec="seconds")
    reason = os.environ.get("EXPERIMENT_REASON") or (
        "Backfilled from an existing artifact." if backfill else "Recorded after a write under experiment_logs.")
    md = [f"### {date} · `{rel(path)}`\n",
          f"<!-- exp-entry:{rel(path)} -->\n",
          f"- **记录时间**: {generated_at}；agent: `{agent}`；date source: `{date_source}`\n",
          f"- **实验缘由/对话记录**: {reason} Conversation reference: `{conversation_ref(hook_event, agent, backfill)}`\n"]
    if manifest:
        facts = "；".join(f"{key}=`{manifest[key]}`" for key in
                         ("experiment_id", "openspec_change_id", "status", "reproducibility_level") if manifest.get(key) is not None)
        md.append(f"- **运行身份**: {facts}；manifest: `{manifest_file}`\n")
        if manifest.get("last_verified_progress"):
            md.append(f"- **最近核验**: {' '.join(str(manifest['last_verified_progress']).split())[:300]}\n")
    else:
        md.append("- **运行身份**: 未找到 manifest；这不是已登记的运行，或 manifest 尚未写入。\n")
    if excerpt:
        md.append(f"- **摘要摘录**（来源 `{summary_file}`，结论以报告和复核为准）:\n")
        md.extend(f"  - {line}\n" for line in excerpt)
    changes = code_changes()
    if changes and not backfill:
        md.append("- **当时的未提交改动**: " + "; ".join(f"`{c}`" for c in changes) + "\n")
    md.append(f"- **文件统计**: files={sig['n_files']}, size={sig['total_size']} bytes, signature={sig['sha1'][:12]}\n\n")
    return "".join(md), {"date": date, "path": rel(path), "signature": sig, "generated_at": generated_at}


def upsert_entries(entries: List[Tuple[str, str]]) -> None:
    ensure_files()
    text = canonicalize_managed_text(EXP_MD.read_text(encoding="utf-8"))
    for entry_id, md in entries:
        pattern = re.compile(rf"(?ms)^### [^\n]*\n<!-- exp-entry:{re.escape(entry_id)} -->\n.*?(?=^### |^<!-- experiment-log-hook:end -->|\Z)")
        existing = pattern.search(text)
        if existing:
            # Refresh generated fields without attributing an old experiment to
            # the session that happened to re-scan it.
            for prefix in PROVENANCE_PREFIXES:
                original = next((line for line in existing.group().splitlines() if line.startswith(prefix)), None)
                if original:
                    md = "\n".join(original if line.startswith(prefix) else line for line in md.splitlines())
            text = pattern.sub(lambda _: "\n" + md.rstrip() + "\n", text)
        else:
            end = text.index(END_MARKER)
            text = text[:end] + md + text[end:]
    EXP_MD.write_text(canonicalize_managed_text(text), encoding="utf-8")


def write_unloaded(label: str, payload: str, exc: Optional[BaseException] = None) -> Path:
    UNLOADED.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)[:120]
    out = UNLOADED / f"{now_stamp()}_{safe}.md"
    body = ["# Unloaded experiment-log hook payload\n\n", payload, "\n"]
    if exc is not None:
        body.extend(["\n## Exception\n\n```text\n", "".join(traceback.format_exception(exc)), "```\n"])
    out.write_text("".join(body), encoding="utf-8")
    return out


def run_once(agent: str, hook_event: Dict[str, Any], backfill: bool = False, force: bool = False) -> int:
    ensure_files()
    repair_markdown_index()
    state = load_state()
    state.setdefault("experiments", {})
    # A checkout may deliberately omit archived or remote run directories.
    # Discovery updates present roots; absence alone never retires an entry.
    entries: List[Tuple[str, str]] = []
    updated: Dict[str, Dict[str, Any]] = {}
    for path in list_experiment_roots():
        entry_id = rel(path)
        try:
            sig = signature(path)
        except FileNotFoundError:
            continue
        if not (backfill or force) and state["experiments"].get(entry_id, {}).get("signature", {}).get("sha1") == sig["sha1"]:
            continue
        try:
            md, meta = build_entry(path, agent=agent, hook_event=hook_event, backfill=backfill)
            entries.append((entry_id, md))
            updated[entry_id] = meta
        except Exception as exc:
            write_unloaded(entry_id, f"Failed to build entry for `{entry_id}`", exc)
    if not entries:
        return 0
    try:
        upsert_entries(entries)
        state["experiments"].update(updated)
        state["last_run"] = dt.datetime.now().isoformat(timespec="seconds")
        save_state(state)
        return len(entries)
    except Exception as exc:
        write_unloaded("append_failed", "\n\n".join(md for _, md in entries), exc)
        return -1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-hook", action="store_true", help="read the client's hook JSON from stdin when present")
    ap.add_argument("--backfill", action="store_true", help="index every existing item, marked as backfilled")
    ap.add_argument("--force", action="store_true", help="refresh entries even when nothing changed")
    ap.add_argument("--watch", action="store_true", help="poll for changes until interrupted")
    ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--agent", default=os.environ.get("AGENT_NAME", "auto"))
    args = ap.parse_args()
    hook_event = read_hook_stdin() if args.from_hook else {}
    if args.agent == "auto":
        args.agent = hook_event.get("source_app") or hook_event.get("agent") or os.environ.get("AGENT_NAME") or "unknown"
    if args.watch:
        ensure_files()
        while True:
            run_once(agent=args.agent, hook_event=hook_event, backfill=False, force=args.force)
            time.sleep(args.interval)
    n = run_once(agent=args.agent, hook_event=hook_event, backfill=args.backfill, force=args.force)
    if not args.from_hook:
        print(f"experiment_log_hook updated={n}")
    return 0 if n >= 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
