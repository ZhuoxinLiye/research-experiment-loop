#!/usr/bin/env python3
"""Toy experiment: does standardizing features change nearest-centroid accuracy?

Two data settings, two conditions, paired by seed:

  anisotropic  one uninformative feature has a much larger variance than the others
  isotropic    every feature has the same variance (negative control)

Each row of predictions.jsonl holds the true labels and the predictions of one
(setting, seed, condition), so the primary metric can be recomputed from that
file alone. The experiment itself uses the standard library only; the run
helper it reports to needs PyYAML.

  python3 src/toy_experiment.py --run experiment_logs/<run_id> --preflight
  python3 src/toy_experiment.py --run experiment_logs/<run_id>
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/ops"))
import research_run_support as support  # noqa: E402

DIMS = 5
SETTINGS = ("anisotropic", "isotropic")
CONDITIONS = ("raw", "standardized")


def make_split(setting_index: int, seed: int, split: int, n: int, shift: float, noise_std: float):
    """Balanced two-class Gaussian data. Feature 0 carries the signal; the last feature is noise scaled by noise_std."""
    rng = random.Random(1_000_000 * setting_index + 1_000 * seed + split)
    rows = []
    for i in range(n):
        label = i % 2
        x = [rng.gauss(0.0, 1.0) for _ in range(DIMS)]
        x[0] += shift * label
        x[DIMS - 1] *= noise_std
        rows.append((x, label))
    return rows


def fit_standardizer(train):
    """Per-feature mean and standard deviation from the training split only (no test statistics)."""
    stats = []
    for d in range(DIMS):
        values = [x[d] for x, _ in train]
        mean = sum(values) / len(values)
        std = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
        stats.append((mean, std or 1.0))
    return stats


def transform(rows, stats):
    return [([(x[d] - stats[d][0]) / stats[d][1] for d in range(DIMS)], label) for x, label in rows]


def nearest_centroid(train, test):
    centroids = {}
    for label in (0, 1):
        members = [x for x, y in train if y == label]
        centroids[label] = [sum(x[d] for x in members) / len(members) for d in range(DIMS)]
    predictions = []
    for x, _ in test:
        distance = {label: sum((x[d] - c[d]) ** 2 for d in range(DIMS)) for label, c in centroids.items()}
        predictions.append(0 if distance[0] <= distance[1] else 1)
    return predictions


def measure(config: dict, seeds: list[int]) -> list[dict]:
    rows = []
    for setting_index, setting in enumerate(SETTINGS):
        for seed in seeds:
            train = make_split(setting_index, seed, 0, config["n_train"], config["shift"], config["noise_std"][setting])
            test = make_split(setting_index, seed, 1, config["n_test"], config["shift"], config["noise_std"][setting])
            labels = "".join(str(y) for _, y in test)
            for condition in CONDITIONS:
                if condition == "standardized":
                    stats = fit_standardizer(train)
                    predictions = nearest_centroid(transform(train, stats), transform(test, stats))
                else:
                    predictions = nearest_centroid(train, test)
                rows.append({"setting": setting, "seed": seed, "condition": condition,
                             "labels": labels, "predictions": "".join(map(str, predictions))})
    return rows


def accuracy(row: dict) -> float:
    return sum(a == b for a, b in zip(row["labels"], row["predictions"])) / len(row["labels"])


def bootstrap_interval(values: list[float], resamples: int, seed: int) -> tuple[float, float]:
    """Percentile bootstrap over seeds, as frozen in the protocol."""
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(resamples))
    return means[int(0.025 * resamples)], means[int(0.975 * resamples) - 1]


def summarize(rows: list[dict], config: dict) -> dict:
    summary = {"rows": len(rows), "settings": {}}
    for setting_index, setting in enumerate(SETTINGS):
        by_seed: dict = {}
        for row in rows:
            if row["setting"] == setting:
                by_seed.setdefault(row["seed"], {})[row["condition"]] = accuracy(row)
        seeds = sorted(by_seed)
        differences = [by_seed[s]["standardized"] - by_seed[s]["raw"] for s in seeds]
        low, high = bootstrap_interval(differences, config["bootstrap_resamples"], config["bootstrap_seed"] + setting_index)
        summary["settings"][setting] = {
            "n_seeds": len(seeds),
            "mean_raw": sum(by_seed[s]["raw"] for s in seeds) / len(seeds),
            "mean_standardized": sum(by_seed[s]["standardized"] for s in seeds) / len(seeds),
            "mean_difference": sum(differences) / len(differences),
            "ci_low": low, "ci_high": high, "differences": differences,
        }
    return summary


def verdict(summary: dict, threshold: float) -> str:
    """The pre-registered branches; a result none of them covers would be a design defect."""
    main, control = summary["settings"]["anisotropic"], summary["settings"]["isotropic"]
    if main["ci_high"] < threshold:
        return "refuted"
    if main["ci_low"] <= threshold:
        return "inconclusive"
    return "supported" if abs(control["mean_difference"]) < threshold else "bounded"


def integrity_problems(rows: list[dict], seeds: list[int], n_test: int) -> list[str]:
    problems = []
    keys = [(r["setting"], r["seed"], r["condition"]) for r in rows]
    expected = {(s, seed, c) for s in SETTINGS for seed in seeds for c in CONDITIONS}
    if len(keys) != len(set(keys)) or set(keys) != expected:
        problems.append(f"expected {len(expected)} unique (setting, seed, condition) rows, found {len(keys)} ({len(set(keys))} unique)")
    labels = {}
    for row in rows:
        if len(row["labels"]) != n_test or len(row["predictions"]) != n_test:
            problems.append(f"{row['setting']}/{row['seed']}/{row['condition']}: wrong number of test items")
        if labels.setdefault((row["setting"], row["seed"]), row["labels"]) != row["labels"]:
            problems.append(f"{row['setting']}/{row['seed']}: the two conditions were not evaluated on the same items")
    return problems


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--run", required=True, help="run directory created by research_run_support.py init")
    cli.add_argument("--preflight", action="store_true", help="two seeds only: check pairing and row counts, write no results")
    args = cli.parse_args()
    run = (ROOT / args.run).resolve()
    support.verify(run, root=ROOT)  # stop if the protocol, the configuration or this file changed since registration
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    log = (run / "logs/driver.log").open("a", encoding="utf-8")

    if args.preflight:
        seeds = config["seeds"][:2]
        problems = integrity_problems(measure(config, seeds), seeds, config["n_test"])
        (run / "preflight.json").write_text(json.dumps({"seeds": seeds, "problems": problems}, indent=2) + "\n", encoding="utf-8")
        log.write(f"preflight on seeds {seeds}: {'ok' if not problems else problems}\n")
        support.checkpoint(run, "blocked" if problems else "preflight",
                           f"preflight on {len(seeds)} seeds: " + ("pairing and row counts hold" if not problems else "; ".join(problems)),
                           "fix the runner, then register a new run" if problems else "start the full run", root=ROOT)
        return int(bool(problems))

    seeds = config["seeds"]
    support.checkpoint(run, "running", f"0/{len(seeds)} seeds", "wait for the runner to finish", root=ROOT, **support.start_fields())
    rows = measure(config, seeds)
    problems = integrity_problems(rows, seeds, config["n_test"])
    with (run / "predictions.jsonl").open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row) + "\n")
    if problems:
        log.write(f"integrity failed: {problems}\n")
        support.checkpoint(run, "invalid", "integrity checks failed: " + "; ".join(problems), "fix the runner, then register a new run", root=ROOT)
        return 1
    summary = summarize(rows, config)
    summary["verdict"] = verdict(summary, config["threshold"])
    (run / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    log.write(f"{len(seeds)} seeds, {len(rows)} rows, verdict {summary['verdict']}\n")
    support.checkpoint(run, "completed", f"{len(seeds)}/{len(seeds)} seeds; {len(rows)} rows written; integrity checks passed",
                       "independent recompute from predictions.jsonl (R1)", root=ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
