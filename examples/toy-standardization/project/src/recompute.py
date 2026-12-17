#!/usr/bin/env python3
"""Independent recompute (R1) for the toy experiment.

Reads only the saved raw artifact (predictions.jsonl) and the frozen
configuration, recomputes every reported number with its own code, and compares
them with summary.json. It imports nothing from the runner: a bug there cannot
be copied here by construction. Standard library only.

  python3 src/recompute.py --run experiment_logs/<run_id>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = 1e-12  # frozen in the protocol: counts and keys exact, floating-point metrics within this absolute difference


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--run", required=True)
    args = cli.parse_args()
    run = (ROOT / args.run).resolve()
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    reported = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    raw = (run / "predictions.jsonl").read_bytes()
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]

    checks = []

    def check(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    keys = [(row["setting"], row["seed"], row["condition"]) for row in rows]
    settings = sorted(config["noise_std"])
    wanted = {(setting, seed, condition) for setting in settings for seed in config["seeds"] for condition in ("raw", "standardized")}
    check("row count and keys", len(keys) == len(wanted) and set(keys) == wanted and len(set(keys)) == len(keys),
          f"{len(keys)} rows, {len(set(keys))} unique keys, {len(wanted)} expected")
    check("reported row count", reported.get("rows") == len(rows), f"summary says {reported.get('rows')}, file has {len(rows)}")
    lengths = {len(row["labels"]) for row in rows} | {len(row["predictions"]) for row in rows}
    check("test items per row", lengths == {config["n_test"]}, f"lengths found: {sorted(lengths)}; expected {config['n_test']}")
    paired = defaultdict(set)
    for row in rows:
        paired[(row["setting"], row["seed"])].add(row["labels"])
    check("both conditions scored on the same items", all(len(v) == 1 for v in paired.values()),
          f"{sum(len(v) != 1 for v in paired.values())} (setting, seed) pairs with differing labels")

    def finish(worst: float, recomputed: dict, branch: str) -> int:
        passed = all(item["passed"] for item in checks)
        result = {
            "level": "R1", "result": "passed" if passed else "failed",
            "command": "python3 src/recompute.py --run " + args.run,
            "input": {"file": "predictions.jsonl", "sha256": hashlib.sha256(raw).hexdigest(), "rows": len(rows)},
            "tolerance": {"counts_and_keys": "exact", "floating_point_absolute": TOLERANCE},
            "largest_absolute_difference": worst, "recomputed": recomputed, "branch": branch, "checks": checks,
        }
        (run / "reproducibility.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"R1 recompute {result['result']}: {sum(c['passed'] for c in checks)}/{len(checks)} checks, "
              f"largest absolute difference {worst if worst is None else format(worst, '.3g')}, branch {branch}")
        return int(not passed)

    if not all(item["passed"] for item in checks):
        # The saved file is not the one the protocol describes: statistics over it would mean nothing.
        return finish(None, {}, "invalid")

    accuracy = {}
    for row in rows:
        hits = sum(1 for truth, guess in zip(row["labels"], row["predictions"]) if truth == guess)
        accuracy[(row["setting"], row["seed"], row["condition"])] = hits / len(row["labels"])

    worst = 0.0
    recomputed = {}
    for index, setting in enumerate(sorted(settings, key=lambda name: ("anisotropic", "isotropic").index(name))):
        seeds = sorted(config["seeds"])
        diffs = [accuracy[(setting, seed, "standardized")] - accuracy[(setting, seed, "raw")] for seed in seeds]
        generator = random.Random(config["bootstrap_seed"] + index)
        resampled = []
        for _ in range(config["bootstrap_resamples"]):
            draw = [generator.choice(diffs) for _ in diffs]
            resampled.append(sum(draw) / len(draw))
        resampled.sort()
        mine = {
            "n_seeds": len(seeds),
            "mean_raw": sum(accuracy[(setting, seed, "raw")] for seed in seeds) / len(seeds),
            "mean_standardized": sum(accuracy[(setting, seed, "standardized")] for seed in seeds) / len(seeds),
            "mean_difference": sum(diffs) / len(diffs),
            "ci_low": resampled[int(0.025 * len(resampled))],
            "ci_high": resampled[int(0.975 * len(resampled)) - 1],
        }
        recomputed[setting] = mine
        theirs = reported["settings"][setting]
        check(f"{setting}: number of seeds", mine["n_seeds"] == theirs["n_seeds"], f"{mine['n_seeds']} vs {theirs['n_seeds']}")
        for field in ("mean_raw", "mean_standardized", "mean_difference", "ci_low", "ci_high"):
            gap = abs(mine[field] - theirs[field])
            worst = max(worst, gap)
            check(f"{setting}: {field}", gap <= TOLERANCE, f"recomputed {mine[field]!r}, reported {theirs[field]!r}, |difference| {gap:.3g}")

    threshold = config["threshold"]
    main_setting, control = recomputed["anisotropic"], recomputed["isotropic"]
    if main_setting["ci_high"] < threshold:
        branch = "refuted"
    elif main_setting["ci_low"] <= threshold:
        branch = "inconclusive"
    else:
        branch = "supported" if abs(control["mean_difference"]) < threshold else "bounded"
    check("pre-registered branch", branch == reported.get("verdict"), f"recomputed {branch}, reported {reported.get('verdict')}")

    return finish(worst, recomputed, branch)


if __name__ == "__main__":
    sys.exit(main())
