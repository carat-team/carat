"""Audit retained text candidates on untouched real cards without expert labels."""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import random
from collections import Counter
from pathlib import Path
from typing import Any, cast

import numpy as np

from data import to_card, write_json
from evaluation import configured_checks
from predict import predict
from selection import RETAINED_MODEL_TASKS
from synthesis import TASKS

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "artifacts" / "synthetic_checks" / "results",
    )
    parser.add_argument("--weights-dir", type=Path, required=True)
    args = parser.parse_args()
    with gzip.open(args.artifacts_dir / "source_groups.jsonl.gz", "rt", encoding="utf-8") as source:
        rows = [json.loads(line) for line in source]
    rows = [row for row in rows if row["split"] == "test"]
    random.Random(42).shuffle(rows)
    rows = rows[:1000]
    cases: list[dict[str, Any]] = [
        {
            "case_id": row["source_group"],
            "attributes": to_card(row).model_dump(by_alias=True, exclude_none=True),
        }
        for row in rows
    ]
    checks = configured_checks(args.weights_dir)
    reports: list[dict[str, Any]] = []
    review: list[dict[str, Any]] = []
    for task in TASKS:
        if task.check_id not in RETAINED_MODEL_TASKS:
            continue
        samples: list[dict[str, Any]] = [dict(case, task=task.check_id) for case in cases]
        model_path = args.artifacts_dir / "models" / task.check_id / "model.joblib"
        import joblib

        threshold = float(cast(Any, joblib).load(model_path)["threshold"])
        predictions = predict(model_path, samples, args.artifacts_dir)
        flags = np.asarray([prediction["score"] >= threshold for prediction in predictions], dtype=int)
        report: dict[str, Any] = {
            "task": task.check_id,
            "n": len(samples),
            "model_warning_fraction": float(flags.mean()),
            "gold_available": False,
            "eligible_coverage": len(samples) / len(cases),
        }
        algorithm = checks.get(task.check_id)
        statuses: list[str] = []
        if algorithm is not None:
            statuses = [algorithm.run(to_card(row)).status.value for row in rows]
            report["algorithm_statuses"] = dict(Counter(statuses))
        report["limits"] = "No expert labels; warning frequency is not precision, recall or proof of improvement"
        queued = 0
        for index, sample in enumerate(samples):
            if (
                not report["gold_available"]
                and queued < 50
                and (flags[index] or (statuses and statuses[index] in ("WARNING", "REVIEW")))
            ):
                review.append(
                    {
                        **sample,
                        "expert_label": None,
                        "model_score": predictions[index]["score"],
                        "algorithm_status": statuses[index] if statuses else None,
                    }
                )
                queued += 1
        reports.append(report)
        logger.info("Real holdout audit: %s", task.check_id)
    write_json(
        args.results_dir / "real_transfer_audit.json",
        {
            "rows": len(cases),
            "source_split": "test only",
            "date_window": {
                "min": min(row["created_at"] for row in rows),
                "max": max(row["created_at"] for row in rows),
            },
            "reports": reports,
        },
    )
    path = args.artifacts_dir / "real_review_queue.jsonl"
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in review), encoding="utf-8")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
