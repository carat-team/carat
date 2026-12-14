"""Evaluate team predictions by case ID without retraining or changing the frozen test set."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, cast

import numpy as np

from data import write_json
from evaluation import bootstrap, metrics


def score(
    cases: list[dict[str, Any]], predictions: list[dict[str, Any]], task: str, split: str, threshold: float
) -> dict[str, Any]:
    lookup: dict[str, dict[str, Any]] = {}
    for prediction in predictions:
        key = prediction["case_id"]
        if key in lookup:
            raise ValueError(f"Duplicate prediction ID: {key}")
        lookup[key] = prediction
    target = [case for case in cases if case["task"] == task and case["split"] == split]
    if not target:
        raise ValueError("Requested task/split has no labelled cases")
    missing = [case["case_id"] for case in target if case["case_id"] not in lookup]
    if missing:
        raise ValueError(f"Missing predictions: {len(missing)}; incomplete submissions cannot inflate coverage")
    if all("status" in lookup[case["case_id"]] for case in target):
        statuses = [lookup[case["case_id"]]["status"] for case in target]
        allowed = {"PASS", "WARNING", "REVIEW", "NOT_CHECKED", "ERROR"}
        if not set(statuses) <= allowed:
            raise ValueError("Unknown algorithm status")
        labels = np.asarray([case["label"] for case in target])
        decisions = np.asarray([status == "WARNING" for status in statuses], dtype=int)
        decided = np.asarray([status in ("PASS", "WARNING") for status in statuses], dtype=bool)
        from collections import Counter

        return {
            "task": task,
            "split": split,
            "status_counts": dict(Counter(statuses)),
            "decided_coverage": float(decided.mean()),
            "warning_detection_on_all": metrics(labels, decisions),
            "decided_only": metrics(labels[decided], decisions[decided]) if decided.any() else None,
        }
    values = np.asarray([float(lookup[case["case_id"]]["score"]) for case in target])
    if not np.isfinite(values).all() or np.any((values < 0) | (values > 1)):
        raise ValueError("Prediction scores must be finite values between 0 and 1")
    labels = np.asarray([case["label"] for case in target])
    decisions = (values >= threshold).astype(int)
    return {
        "task": task,
        "split": split,
        "threshold": threshold,
        **metrics(labels, decisions, values),
        "group_bootstrap_95ci": bootstrap(labels, decisions, [case["source_group"] for case in target], 42),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--split", choices=("test", "test_raw", "challenge"), default="test")
    threshold_group = parser.add_mutually_exclusive_group(required=True)
    threshold_group.add_argument("--threshold", type=float, help="Freeze using validation, never tune on test")
    threshold_group.add_argument("--model", type=Path, help="Read the frozen threshold from a trusted research model")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    threshold = args.threshold
    if args.model is not None:
        import joblib

        model = cast(Any, joblib).load(args.model)
        if model["task"] != args.task:
            raise ValueError("Model task does not match the requested evaluation")
        threshold = float(model["threshold"])
    cases = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines()]
    predictions = [json.loads(line) for line in args.predictions.read_text(encoding="utf-8").splitlines()]
    write_json(args.output, score(cases, predictions, args.task, args.split, threshold))


if __name__ == "__main__":
    main()
