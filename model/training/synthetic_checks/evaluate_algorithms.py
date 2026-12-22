"""Run the actual registered checks on public benchmark inputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from evaluation import algorithm_predictions, configured_checks


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--weights-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    samples = [json.loads(line) for line in args.inputs.read_text(encoding="utf-8").splitlines()]
    checks = configured_checks(args.weights_dir)
    with args.output.open("w", encoding="utf-8") as target:
        for sample in samples:
            check = checks.get(sample["task"])
            result = (
                algorithm_predictions(check, [sample], args.artifact_root)[0]
                if check
                else {
                    "status": "NOT_CHECKED",
                    "reason_code": "BENCHMARK_CHECK_NOT_IMPLEMENTED",
                }
            )
            target.write(json.dumps({"case_id": sample["case_id"], **result}) + "\n")


if __name__ == "__main__":
    main()
