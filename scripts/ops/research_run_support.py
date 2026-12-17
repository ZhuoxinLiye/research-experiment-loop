#!/usr/bin/env python3
"""Identity and checkpoint helpers for registered research runs.

A runner calls ``initialize`` once before measuring anything. It refuses to
create a run unless the indexed plan is frozen, its protocol still hashes to the
frozen value and execution has been authorized, then records everything the
validator asks of a run: protocol hash, Git state, a snapshot of the source
files the run depends on, configuration hash, data revision, seed, environment
and command. ``execute`` runs the recorded command under supervision: it
records the process before the command starts and how it ended afterwards, then
re-checks the documents, whether or not an agent is still attached. ``checkpoint``
keeps the manifest, the run index and the summary fields of the state pages in
step. ``verify`` reports drift before a resume or a review.

Importable from a runner, or usable from the shell:

  python3 scripts/ops/research_run_support.py init --run experiment_logs/<run_id> \\
      --change <change-id> --config config.json --source path/to/runner.py -- <command ...>
  python3 scripts/ops/research_run_support.py exec --run experiment_logs/<run_id> [--resume]
  python3 scripts/ops/research_run_support.py checkpoint --run experiment_logs/<run_id> \\
      --status checkpointed --progress "200/1000 items" --next "resume from item 200"
  python3 scripts/ops/research_run_support.py verify --run experiment_logs/<run_id>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import research_state  # noqa: E402
from check_research_docs import check  # noqa: E402
from research_profile import load_profile  # noqa: E402
from validate_research_loop import load_mapping, protocol_digest  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SUPPORT_FILES = ("scripts/ops/research_run_support.py", "scripts/ops/validate_research_loop.py",
                 "scripts/ops/research_profile.py")
RUN_STATES = ("preflight", "running", "checkpointed", "interrupted", "blocked", "completed", "invalid")
# Fixed when the run is created; a different value means a different run.
IDENTITY_FIELDS = ("run_id", "experiment_id", "openspec_change_id", "protocol_sha256", "created_at", "git_commit", "branch",
                   "git_dirty", "config_hash", "data_revision", "seed", "code_snapshot_path", "code_snapshot_sha256",
                   "env_lock", "server_id", "command", "cwd", "log_path", "artifact_path", "execution_decision_ref")
# The next actions this helper writes; they reach the front page, so they follow the project's language.
NEXT = {
    "zh": dict(preflight="做运行前检查，然后启动已授权的运行（research_run_support.py exec）",
               waiting="等待进程结束；结束时脚本会记录状态并重新校验",
               review="复核产物：完整性检查，再独立重算主要指标（research-experiment-review）",
               inspect="查看 {log}；然后用 exec --resume 续跑，或把这次运行记为 invalid"),
    "en": dict(preflight="Run the preflight checks, then start the authorized run (research_run_support.py exec)",
               waiting="wait for the process to end; the helper records how it ended and re-checks the documents",
               review="review the outputs: integrity checks, then an independent recompute (research-experiment-review)",
               inspect="read {log}; then resume with exec --resume, or record the run as invalid"),
}
# Starts the command only once its process has been recorded, so a fast command cannot report first.
GATE = "import os, sys; fd = int(sys.argv[1]); go = os.read(fd, 1); os.close(fd); go or sys.exit(70); os.execvp(sys.argv[2], sys.argv[2:])"


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def words(root: Path) -> dict:
    try:
        return NEXT.get(load_profile(root).get("language"), NEXT["zh"])
    except (OSError, ValueError, yaml.YAMLError):
        return NEXT["zh"]


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path: Path, data: dict) -> None:
    path = Path(path)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()


def authorized_plan(root: Path, change: str) -> dict:
    """Return the indexed plan for ``change`` if, and only if, it may be executed now."""
    errors: list[str] = []
    index = load_mapping(root / "docs/research/ACTIVE_PLAN.md", errors)
    if errors:
        raise RuntimeError("; ".join(errors))
    plans = [p for p in index.get("experiments") or [] if p.get("openspec_change_id") == change]
    if len(plans) != 1:
        raise RuntimeError(f"{change}: expected exactly one indexed plan, found {len(plans)}")
    plan = plans[0]
    if plan.get("protocol_frozen") is not True or plan.get("design_confirmed") is not True:
        raise PermissionError(f"{change}: the protocol is not frozen; register and freeze it before any run")
    if plan.get("execution_authorized") is not True:
        raise PermissionError(f"{change}: execution is not authorized ({plan.get('status')}); design-only plans stay unexecuted")
    if plan.get("status") not in {"frozen", "active"}:
        raise PermissionError(f"{change}: plan status {plan.get('status')} does not accept new runs")
    if protocol_digest(root / "openspec/changes" / change) != plan.get("protocol_sha256"):
        raise RuntimeError(f"{change}: protocol files differ from the frozen hash; go back to planning")
    return plan


def initialize(run, change, config, sources, command, *, gpu="cpu only", root=ROOT) -> dict:
    """Create the run directory and its identity. ``config`` must name ``data_revision`` and ``seed``."""
    root, run = Path(root).resolve(), Path(run)
    run = run if run.is_absolute() else root / run
    if (run / "manifest.json").exists():
        raise RuntimeError("run already exists; use its recorded resume action")
    plan = authorized_plan(root, change)
    for key in ("data_revision", "seed"):
        if config.get(key) is None:
            raise ValueError(f"config needs {key}: write what identifies the data and every random process")
    try:
        commit = git(root, "rev-parse", "HEAD")
    except (OSError, subprocess.CalledProcessError):
        raise RuntimeError("no Git commit to anchor the run to; commit the frozen protocol and the code first") from None
    missing = [path for path in sources if not (root / path).is_file()]
    if missing:
        raise ValueError("source files not found (give repository-relative paths): " + ", ".join(missing))
    # Looked at before the run directory exists, so the run's own files never count. Result
    # directories are not code; anything else that differs from the commit makes the run dirty.
    status = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True, stderr=subprocess.DEVNULL)
    changed = [line[3:] for line in status.splitlines()  # two status letters and a space, then the path
               if line[3:] and not line[3:].startswith("experiment_logs/")]
    run.mkdir(parents=True, exist_ok=True)
    config = {**config, "protocol_sha256": plan["protocol_sha256"]}
    write(run / "config.json", config)
    source_files = sorted({*sources, *(p for p in SUPPORT_FILES if (root / p).is_file())})
    write(run / "code_closure.json", {p: sha(root / p) for p in source_files})
    with tarfile.open(run / "code_snapshot.tar.gz", "w:gz") as archive:
        for path in source_files:
            archive.add(root / path, arcname=path)
    try:
        packages = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True,
                                           stderr=subprocess.DEVNULL, timeout=120)
    except (OSError, subprocess.SubprocessError):
        packages = "unavailable"
    write(run / "env_lock.json", {"python": sys.executable, "version": sys.version,
                                  "platform": platform.platform(), "packages": packages})
    relative = lambda path: str(Path(path).relative_to(root))  # noqa: E731
    manifest = dict(
        run_id=run.name, experiment_id=plan["experiment_id"], openspec_change_id=change,
        protocol_sha256=plan["protocol_sha256"], status="preflight", created_at=now(),
        git_commit=commit, branch=git(root, "branch", "--show-current") or "detached",
        git_dirty=bool(changed), git_dirty_paths=changed[:50],
        config_hash=sha(run / "config.json"), data_revision=config["data_revision"], seed=config["seed"],
        code_snapshot_path=relative(run / "code_snapshot.tar.gz"),
        code_snapshot_sha256=sha(run / "code_snapshot.tar.gz"), env_lock=relative(run / "env_lock.json"),
        server_id=socket.gethostname(), gpu_info=gpu,
        command=shlex.join(command), resume_command=shlex.join(command), cwd=str(root),
        log_path=relative(run / "logs/driver.log"), artifact_path=relative(run),
        execution_decision_ref=plan.get("execution_decision_ref", "unknown"),
        reproducibility_level="R0", pid="not_started",
        next_action=words(root)["preflight"],
        last_verified_progress="Identity initialized")
    (run / "logs").mkdir(exist_ok=True)
    write(run / "manifest.json", manifest)
    index_run(root, run, manifest)
    return manifest


def index_run(root: Path, run: Path, manifest: dict) -> list[str]:
    """Mirror the manifest in the run index; the summary fields of the state pages follow.

    Never raises: a runner must not die because a document cannot be read. What went wrong is
    printed and comes back at the next session start.
    """
    record = {k: manifest[k] for k in ("run_id", "openspec_change_id", "status", "last_verified_progress", "next_action")}
    record["manifest_path"] = str((run / "manifest.json").relative_to(root))
    if manifest.get("reproducibility_path"):
        record["reproducibility_path"] = manifest["reproducibility_path"]
    try:
        notes = research_state.record_run(root, record)
    except (research_state.StateError, OSError, ValueError, yaml.YAMLError) as exc:
        notes = [f"warning: the run index was not updated: {exc}"]
    for note in notes:
        if note.startswith("warning"):
            print(note, file=sys.stderr)
    return notes


def verify(run, *, root=ROOT) -> dict:
    """Raise if configuration, protocol or source files changed since ``initialize``."""
    root, run = Path(root).resolve(), Path(run)
    run = run if run.is_absolute() else root / run
    manifest = load(run / "manifest.json")
    if sha(run / "config.json") != manifest["config_hash"]:
        raise RuntimeError("config drift")
    if protocol_digest(root / "openspec/changes" / manifest["openspec_change_id"]) != manifest["protocol_sha256"]:
        raise RuntimeError("protocol drift")
    for path, digest in load(run / "code_closure.json").items():
        if sha(root / path) != digest:
            raise RuntimeError("source drift: " + path)
    return manifest


def record_checkpoint(run, status, progress, next_action, *, root=ROOT, **fields) -> tuple[dict, list[str]]:
    """``checkpoint``, also returning what changed in the state pages."""
    if status not in RUN_STATES:
        raise ValueError(f"unknown run status {status}")
    root, run = Path(root).resolve(), Path(run)
    run = run if run.is_absolute() else root / run
    manifest = load(run / "manifest.json")
    frozen = sorted(key for key in fields if key in IDENTITY_FIELDS and fields[key] != manifest.get(key))
    if frozen:
        raise ValueError("a checkpoint cannot rewrite the run's identity (" + ", ".join(frozen) + "); register a new run instead")
    manifest.update(status=status, last_verified_progress=progress, next_action=next_action,
                    last_updated=now(), **fields)
    write(run / "manifest.json", manifest)
    return manifest, index_run(root, run, manifest)


def checkpoint(run, status, progress, next_action, *, root=ROOT, **fields) -> dict:
    """Update the manifest and the run index together; the fields that restate them elsewhere follow.

    A frozen plan becomes active with its first started run, and CURRENT shows running or blocked
    as the primary run does. What only a person can say (findings, the next action) is untouched.
    """
    return record_checkpoint(run, status, progress, next_action, root=root, **fields)[0]


def start_fields(pid: int | None = None) -> dict:
    """PID and start time of a process (default: the caller), so a later session can tell it from a reused PID."""
    fields = dict(pid=pid or os.getpid(), started_at=now())
    try:
        fields["start_ticks"] = Path(f"/proc/{fields['pid']}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        pass  # no procfs on this platform; started_at still disambiguates
    return fields


def process_state(manifest: dict) -> str:
    """Whether the process a manifest names is still there: alive, gone, elsewhere (another host) or unknown."""
    if manifest.get("server_id") != socket.gethostname():
        return "elsewhere"
    try:
        pid = int(manifest.get("pid"))
    except (TypeError, ValueError):
        return "unknown"
    if Path("/proc/self/stat").is_file():
        try:
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        except (OSError, IndexError):
            return "gone"
        recorded = manifest.get("start_ticks")
        # a zombie has ended; a different start time means the number now belongs to another process
        return "gone" if fields[0] == "Z" or (recorded not in (None, "") and str(recorded) != fields[19]) else "alive"
    if os.name != "posix":
        return "unknown"  # there is no harmless way to probe a process id here
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return "gone"
    except OSError:
        return "alive"  # it exists and belongs to someone else
    return "alive"


def execute(run, *, resume=False, root=ROOT) -> int:
    """Run the recorded command under supervision and return its exit status.

    The process is recorded before the command starts and its end is recorded when it exits, with
    the documents re-checked, by this process and not by an agent: a run that finishes overnight
    does not stay 'running' on the pages. If the runner said how it ended (a checkpoint of its
    own), that stands; otherwise exit status 0 is recorded as completed and anything else as
    interrupted. Completed means the process ended normally, not that the result holds.
    """
    root, run = Path(root).resolve(), Path(run)
    run = run if run.is_absolute() else root / run
    manifest = verify(run, root=root)  # configuration, protocol and sources are what was registered
    authorized_plan(root, manifest["openspec_change_id"])  # still frozen and authorized today
    status = manifest.get("status")
    if status in ("completed", "invalid"):
        raise RuntimeError(f"this run has ended ({status}); results are not overwritten: register a new run")
    if status == "running" and process_state(manifest) == "alive":
        raise RuntimeError(f"already running as process {manifest.get('pid')}")
    if status != "preflight" and not resume:
        raise RuntimeError(f"this run was started before ({status}); look at its log and partial output, then pass --resume "
                           "to run its recorded resume command")
    command = shlex.split(manifest.get("resume_command") or manifest["command"]) if resume else shlex.split(manifest["command"])
    if not command or not shutil.which(command[0]):
        raise RuntimeError(f"cannot find the recorded command: {manifest['command']}")
    log = root / manifest["log_path"]
    log.parent.mkdir(parents=True, exist_ok=True)
    child = None

    def forward(signum, _frame):
        if child is not None and child.poll() is None:
            child.send_signal(signum)

    with log.open("ab") as out:
        def note(text: str) -> None:
            out.write(f"[research_run_support {now()}] {text}\n".encode("utf-8"))
            out.flush()

        handlers = {}
        for name in ("SIGTERM", "SIGINT", "SIGHUP"):
            number = getattr(signal, name, None)
            if number is not None and signal.getsignal(number) is not signal.SIG_IGN:  # ignored (nohup) stays ignored
                try:
                    handlers[number] = signal.signal(number, forward)
                except (ValueError, OSError):
                    pass  # not the main thread: the caller handles signals
        try:
            note("starting: " + shlex.join(command))
            started = "process started" if status == "preflight" else manifest.get("last_verified_progress") or "process resumed"
            waiting = words(root)["waiting"]
            if os.name == "posix":
                gate, release = os.pipe()
                child = subprocess.Popen([sys.executable, "-c", GATE, str(gate), *command], cwd=root, stdout=out,
                                         stderr=subprocess.STDOUT, pass_fds=(gate,))
                os.close(gate)
                checkpoint(run, "running", started, waiting, root=root, **start_fields(child.pid))
                os.write(release, b"1")
                os.close(release)
            else:
                child = subprocess.Popen(command, cwd=root, stdout=out, stderr=subprocess.STDOUT)
                checkpoint(run, "running", started, waiting, root=root, **start_fields(child.pid))
            print(f"{manifest['run_id']}: running as process {child.pid}; output goes to {manifest['log_path']}", flush=True)
            code = child.wait()
        finally:
            for number, handler in handlers.items():
                signal.signal(number, handler)
        manifest = load(run / "manifest.json")
        how = f"ended by signal {-code}" if code < 0 else f"process exited with status {code}"
        if manifest.get("status") == "running":  # the runner did not say how it ended
            last = manifest.get("last_verified_progress")
            progress = (f"{last}; " if last and last != "process started" else "") + how
            status, following = ("completed", words(root)["review"]) if code == 0 else (
                "interrupted", words(root)["inspect"].format(log=manifest["log_path"]))
        else:
            status, progress, following = manifest["status"], manifest.get("last_verified_progress") or how, manifest.get("next_action") or "review"
        manifest, changes = record_checkpoint(run, status, progress, following, root=root, exit_code=code, ended_at=now())
        try:
            errors = check(root, check_openspec=False)[0]
            verdict = "documents: OK" if not errors else f"documents: {len(errors)} problem(s): " + "; ".join(errors[:3])
        except Exception as exc:  # the run has ended either way; say that the check itself failed
            verdict = f"documents: the check could not run ({exc})"
        note(f"{how}; recorded as {status}; {verdict}")
        try:
            hook = root / "scripts/hooks/experiment_log_hook.py"
            if load_profile(root).get("experiment_log_hook") and hook.is_file():
                subprocess.run([sys.executable, str(hook), "--agent", "run-helper"], cwd=root, stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=300)
        except (OSError, ValueError, subprocess.SubprocessError, yaml.YAMLError):
            pass  # the index is a locator; the next hook run catches up
    print(f"{manifest['run_id']}: {status} ({progress})")
    for line in (*research_state.summarize([change for change in changes if not change.startswith("warning")]), verdict):
        print(line)
    return code


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--root", type=Path, default=ROOT)
    commands = cli.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init", help="create a run directory with its identity")
    init.add_argument("--run", required=True)
    init.add_argument("--change", required=True)
    init.add_argument("--config", required=True, type=Path, help="JSON file with data_revision, seed and run settings")
    init.add_argument("--source", action="append", default=[], help="repository-relative source file the run depends on")
    init.add_argument("--gpu", default="cpu only")
    init.add_argument("command", nargs=argparse.REMAINDER, help="the launch command, after --")
    launch = commands.add_parser("exec", help="run the recorded command; record its process, how it ended, and re-check the documents")
    launch.add_argument("--run", required=True)
    launch.add_argument("--resume", action="store_true", help="the run was started before: run its recorded resume command")
    point = commands.add_parser("checkpoint", help="record verified progress")
    point.add_argument("--run", required=True)
    point.add_argument("--status", required=True, choices=RUN_STATES)
    point.add_argument("--progress", required=True)
    point.add_argument("--next", required=True, dest="next_action")
    point.add_argument("--pid", type=int, help="process id of the runner; recorded with its start time (needed for status running)")
    point.add_argument("--field", action="append", default=[], metavar="KEY=VALUE",
                       help="another manifest field to record, e.g. reproducibility_level=R1 or known_issues=...")
    check = commands.add_parser("verify", help="detect config, protocol or source drift")
    check.add_argument("--run", required=True)
    args = cli.parse_args()
    changes: list[str] = []
    try:
        if args.action == "exec":
            return execute(args.run, resume=args.resume, root=args.root)
        if args.action == "init":
            command = (args.command[1:] if args.command[:1] == ["--"] else args.command) or ["unknown"]
            manifest = initialize(args.run, args.change, load(args.config), args.source, command,
                                  gpu=args.gpu, root=args.root)
        elif args.action == "checkpoint":
            extra = start_fields(args.pid) if args.pid else {}
            for item in args.field:
                key, separator, value = item.partition("=")
                if not separator or key.strip() in IDENTITY_FIELDS:
                    raise ValueError(f"--field needs KEY=VALUE and cannot rewrite the run's identity: {item}")
                extra[key.strip()] = value
            manifest, changes = record_checkpoint(args.run, args.status, args.progress, args.next_action, root=args.root, **extra)
        else:
            manifest = verify(args.run, root=args.root)
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"{manifest['run_id']}: {manifest['status']} ({manifest['last_verified_progress']})")
    for line in research_state.summarize([change for change in changes if not change.startswith("warning")]):
        print(line)  # warnings were already printed where they arose
    return 0


if __name__ == "__main__":
    sys.exit(main())
