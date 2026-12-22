"""Reproducible local research entry point. Never imported by production packages."""

from __future__ import annotations

import argparse
import json
import logging
import platform
import subprocess
import time
from collections import Counter
from pathlib import Path

import numpy as np
import sklearn

from data import prepare, write_json
from evaluation import run_all
from synthesis import generate, with_raw_variants

logger = logging.getLogger(__name__)


def git_revision() -> str | None:
    repository = Path(__file__).resolve().parents[3]
    try:
        result = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "artifacts" / "synthetic_checks" / "results",
    )
    parser.add_argument(
        "--weights-dir", type=Path, default=Path(__file__).resolve().parents[3] / "algorithms" / "weights"
    )
    parser.add_argument("--stage", choices=("prepare", "generate", "train", "all"), default="all")
    parser.add_argument("--train-pairs", type=int, default=600)
    parser.add_argument("--validation-pairs", type=int, default=200)
    parser.add_argument("--test-pairs", type=int, default=500)
    parser.add_argument("--challenge-pairs", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--tasks", help="Optional comma-separated task IDs for an incremental training rerun")
    args = parser.parse_args()
    started = time.perf_counter()
    if args.stage in ("all", "prepare"):
        logger.info("Preparing and auditing source data")
        representatives = prepare(args.data_dir, args.artifacts_dir, args.results_dir)
    elif args.stage != "train":
        import gzip

        with gzip.open(args.artifacts_dir / "source_groups.jsonl.gz", "rt", encoding="utf-8") as source:
            representatives = [json.loads(line) for line in source]
    else:
        representatives = []
    if args.stage in ("all", "generate"):
        samples = generate(
            representatives,
            args.artifacts_dir,
            args.results_dir,
            args.train_pairs,
            args.validation_pairs,
            args.test_pairs,
            args.challenge_pairs,
            args.seed,
        )
    elif args.stage == "train":
        with (args.artifacts_dir / "cases.jsonl").open(encoding="utf-8") as source:
            samples = [json.loads(line) for line in source]
        samples = with_raw_variants(samples)
        with (args.artifacts_dir / "cases.jsonl").open("w", encoding="utf-8") as target:
            for sample in samples:
                target.write(json.dumps(sample, ensure_ascii=False) + "\n")
        manifest_path = args.results_dir / "dataset_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["rows"] = len(samples)
        manifest["actual_split_rows"] = dict(Counter(sample["split"] for sample in samples))
        write_json(manifest_path, manifest)
    else:
        samples = []
    if args.stage in ("all", "train"):
        run_all(
            samples,
            args.artifacts_dir,
            args.results_dir,
            args.weights_dir,
            args.seed,
            set(args.tasks.split(",")) if args.tasks else None,
        )
    write_json(
        args.results_dir / "run_environment.json",
        {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "numpy": np.__version__,
            "sklearn": sklearn.__version__,
            "seed": args.seed,
            "stage": args.stage,
            "tasks": args.tasks or "all",
            "git_base_commit": git_revision(),
            "elapsed_seconds": time.perf_counter() - started,
            "sample_counts": dict(Counter(sample["split"] for sample in samples)),
            "limits": "Synthetic research baselines only; no models deployed or production thresholds changed",
        },
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
