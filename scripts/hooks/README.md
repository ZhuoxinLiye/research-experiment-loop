# Experiment log hook (optional)

Maintains `experiment_logs/experiment.md`: one entry per top-level item under
`experiment_logs/`, with the time it was first recorded, the agent and
conversation that produced it, the run identity from its manifest and a short
excerpt of its report. The index is a locator, not a result.

Enable it with `experiment_log_hook: true` in `docs/research/PROFILE.md`
(the `research-init` skill asks). The managed block in `AGENTS.md` then tells
every agent to run, after writing result artifacts:

```bash
python3 scripts/hooks/experiment_log_hook.py --from-hook --agent <agent>
```

## Running it automatically

Nothing here needs a particular agent. Three ways, most general first:

1. Start runs with `python3 scripts/ops/research_run_support.py exec --run <run directory>`.
   When the process ends, the helper records how it ended, re-checks the
   documents and runs this hook (as agent `run-helper`). This works with any
   agent and with no agent attached.
2. Jobs started some other way can be covered by the polling watcher:

   ```bash
   scripts/hooks/start_experiment_log_watcher.sh
   ```

3. A client that has its own hooks can call the command as well. For Claude
   Code, for example, add to `.claude/settings.json` (or
   `.claude/settings.local.json`), adjusting the interpreter if needed:

   ```json
   {
     "hooks": {
       "PostToolUse": [
         {
           "matcher": "Write|Edit|Bash",
           "hooks": [
             {"type": "command", "command": "python3 scripts/hooks/experiment_log_hook.py --from-hook --agent claude"}
           ]
         }
       ]
     }
   }
   ```

The hook reads the client's JSON from stdin when present and records
`transcript_path` as the conversation reference. For Codex it records
`CODEX_THREAD_ID` and the local history files that hold that thread.

## Other entry points

- `--backfill`: index everything already under `experiment_logs/`, marked as backfilled.
- `--force`: refresh entries even when nothing changed.

## What it never does

It does not rename, move or delete anything, and it does not retire an entry
because a directory is absent from this checkout. When an entry is refreshed,
the time and conversation that first recorded it are kept.

## Failure path

If the index cannot be written, the pending entries and the traceback are
written under `experiment_logs/unloaded/`.

## Commit guard (optional)

`scripts/hooks/git/pre-commit` runs `scripts/ops/check_research_commit.py --documents`,
which rejects a commit that drops an indexed run or plan, removes an index
entry, breaks an evidence link, or leaves a run index out of step with its
manifest. With `--documents`, a commit that touches research state
(`docs/research/`, `openspec/changes/` or a run manifest) is also stopped
when the document check fails on the working tree; a commit of code alone is
not held up by the state of the documents. Enable it with
`git config core.hooksPath scripts/hooks/git`, or answer yes to the commit
guard when initializing. Set `RESEARCH_LOOP_PYTHON` if the suite's scripts
need an interpreter other than `python3`.

Git hooks are the agent-neutral way to enforce a check: they run for whoever
commits, in any client. The same check is available to a scheduler or CI as
`python3 scripts/ops/research_context.py --pending`, which exits with status
1 while anything is left undone.
