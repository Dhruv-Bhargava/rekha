"""Run with python -m evaluation.evaluate from the repository root."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
from sklearn.metrics import average_precision_score, confusion_matrix

from backend.app.risk import VERSION, assess, utc
from evaluation.generate import generate

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("A · Amount and frequency", "B · Recipient and profile", "C · Timeline and context")


def observation(row):
    observations = []
    for time in sorted({utc(item["occurred_at"]) for item in row["events"]}):
        started = perf_counter()
        visible = [item for item in row["events"] if utc(item["occurred_at"]) <= time]
        result = assess(visible, time, row["history"])
        a = sum(factor["points"] for factor in result["factors"]
                if factor["type"] in {"unusual_amount", "suspicious_frequency"})
        observations.append((time, (a, result["layer1"], result["score"], result["baseline"]),
                             (perf_counter() - started) * 1000))
    return observations


def measure(rows, variant, threshold):
    labels = [row["label"] for row, _ in rows]
    scores = [max(item[1][variant] for item in observations) for _, observations in rows]
    predicted = [score >= threshold for score in scores]
    tn, fp, fn, tp = map(int, confusion_matrix(labels, predicted, labels=[False, True]).ravel())
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    lead = []
    subgroups = {}
    for (row, observations), flagged in zip(rows, predicted):
        if not row["label"]:
            group = subgroups.setdefault(row["kind"], {"alerts": 0, "count": 0})
            group["count"] += 1
            group["alerts"] += int(flagged)
        if row["label"] and flagged:
            first = next(item[0] for item in observations if item[1][variant] >= threshold)
            hours = (row["at"] - first).total_seconds() / 3600
            if hours > 0:
                lead.append(hours)
    timing = [item[2] for _, observations in rows for item in observations]
    return {"threshold": threshold, "matrix": [tn, fp, fn, tp], "precision": precision,
            "recall": recall, "f1": 2 * tp / max(1, 2 * tp + fp + fn),
            "false_positive_rate": fp / max(1, fp + tn), "pr_auc": float(average_precision_score(labels, scores)),
            "p50_ms": float(np.percentile(timing, 50)), "p95_ms": float(np.percentile(timing, 95)),
            "lead_hours": sorted(lead), "detected_before_payment": len(lead) / max(1, tp + fn),
            "missed": fn, "subgroup_false_alerts": subgroups}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--count", type=int, choices=range(300, 501), default=400, metavar="300..500")
    args = parser.parse_args()
    groups = {"validation": [], "test": []}
    for row in generate(args.seed, args.count):
        groups[row["split"]].append((row, observation(row)))
    candidates = ((10, 15, 20, 30), (10, 15, 25, 30, 40, 45), (20, 30, 45, 60, 80))
    variants = {}
    for variant, name in enumerate(NAMES):
        threshold = max(candidates[variant], key=lambda value: (
            measure(groups["validation"], variant, value)["f1"], value))
        variants[name] = measure(groups["test"], variant, threshold)
    code = hashlib.sha256(b"".join((ROOT / path).read_bytes() for path in
        ("backend/app/risk.py", "evaluation/generate.py", "evaluation/evaluate.py"))).hexdigest()
    baseline = measure(groups["test"], 3, variants[NAMES[2]]["threshold"])
    result = {"seed": args.seed, "engine_version": VERSION, "code_digest": code, "variants": variants,
              "matched_v0_baseline": baseline,
              "manifest": {name: len(rows) for name, rows in groups.items()} | {"total": args.count},
              "scenario_counts": {name: dict(Counter(row["kind"] for row, _ in rows))
                                  for name, rows in groups.items()},
              "config": {"threshold_selection": "validation F1; ties prefer higher threshold",
                         "threshold_candidates": candidates, "observation": "after each distinct event time",
                         "split": "disjoint synthetic users, chronological first 70% vs last 30%"},
              "limitations": ["Synthetic data only. Results do not estimate real-world fraud detection.",
                              "Histories are below the default Isolation Forest training minimum.",
                              "Latency measures the shared scoring pipeline for all variants and varies by host.",
                              "Validation thresholds are for this comparison. The live product uses PRD bands.",
                              "Subgroup counts are small. Average precision summarises the precision–recall curve."]}
    path = ROOT / "evaluation/results/results.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()

