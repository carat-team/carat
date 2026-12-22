"""Package frozen text inputs, references and research models for teammates."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import shutil
import subprocess
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from data import digest, write_json
from selection import MODEL_DECISIONS, RETAINED_MODEL_TASKS
from synthesis import TASKS

logger = logging.getLogger(__name__)


def build(artifacts: Path, results: Path, destination: Path) -> dict[str, Any]:
    destination.mkdir(parents=True, exist_ok=True)
    cases = [json.loads(line) for line in (artifacts / "cases.jsonl").read_text(encoding="utf-8").splitlines()]
    ids = [case["case_id"] for case in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate case IDs")
    roles: dict[str, set[str]] = defaultdict(set)
    for case in cases:
        roles[case["source_group"]].add(case["split"].removesuffix("_raw"))
    if any(len(value) > 1 for value in roles.values()):
        raise ValueError("Source identity leakage across train/validation/test/challenge")
    if any(case.get("photo") for case in cases):
        raise ValueError("Text-only benchmark must not include image cases")
    for split in sorted({case["split"] for case in cases}):
        inputs = artifacts / "inputs" / f"{split}.jsonl"
        references = artifacts / "reference" / f"{split}.jsonl"
        inputs.parent.mkdir(exist_ok=True)
        references.parent.mkdir(exist_ok=True)
        with inputs.open("w", encoding="utf-8") as public, references.open("w", encoding="utf-8") as private:
            for case in cases:
                if case["split"] != split:
                    continue
                public.write(
                    json.dumps({key: case[key] for key in ("case_id", "task", "attributes")}, ensure_ascii=False) + "\n"
                )
                private.write(
                    json.dumps(
                        {
                            key: case[key]
                            for key in (
                                "case_id",
                                "task",
                                "label",
                                "expected_status",
                                "source_group",
                                "mutation",
                                "policy",
                            )
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
    conformance: list[dict[str, Any]] = [
        {
            "case_id": f"{task.check_id}-missing-input",
            "task": task.check_id,
            "attributes": {},
            "label": None,
            "expected_status": "NOT_CHECKED",
            "scope": "input_contract_only",
        }
        for task in TASKS
        if task.implemented
    ]
    (artifacts / "conformance.jsonl").write_text(
        "".join(json.dumps(case) + "\n" for case in conformance), encoding="utf-8"
    )
    reports = json.loads((results / "metrics.json").read_text(encoding="utf-8"))
    table: list[dict[str, Any]] = []
    for report in reports:
        for split, entry in report.get("splits", {}).items():
            model, baseline = entry["model"], entry["algorithm"]
            table.append(
                {
                    "task": report["task"],
                    "split": split,
                    "model": report["model"],
                    "n": model["n"],
                    "precision": model["precision"],
                    "recall": model["recall"],
                    "f1": model["f1"],
                    "pr_auc": model["pr_auc"],
                    "f1_ci_low": model["group_bootstrap_95ci"]["f1"][0],
                    "f1_ci_high": model["group_bootstrap_95ci"]["f1"][1],
                    "algorithm_f1_warning_policy": (
                        baseline["warning_detection_on_all"]["f1"]
                        if baseline and baseline["decided_coverage"] > 0
                        else None
                    ),
                    "algorithm_coverage": baseline["decided_coverage"] if baseline else None,
                    "policy": report["policy"],
                    "retained_model": report["task"] in RETAINED_MODEL_TASKS,
                    "model_decision": MODEL_DECISIONS[report["task"]],
                }
            )
    with (destination / "metrics.csv").open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    integrity = {
        "case_rows": len(cases),
        "unique_case_ids": len(ids),
        "source_groups": len(roles),
        "source_group_role_overlap": 0,
        "scope": "text_and_attributes_only",
        "by_split": dict(Counter(case["split"] for case in cases)),
        "by_task": dict(Counter(case["task"] for case in cases)),
        "cases_sha256": digest(artifacts / "cases.jsonl"),
        "retained_models": sorted(RETAINED_MODEL_TASKS),
        "limits": [
            "TNVED/type covers only the two explicitly named dictionary pairs, not all perfume types",
            "R8 covers length constraints only",
            "Templated semantic patterns can repeat across groups; independent real-data validation remains necessary",
        ],
    }
    write_json(results / "integrity.json", integrity)
    write_json(destination / "coverage.json", integrity)
    shutil.copyfile(Path(__file__).parent / "README.md", destination / "README.md")
    dataset_zip = destination / "dataset.zip"
    with zipfile.ZipFile(dataset_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        archive.write(destination / "README.md", "README.md")
        archive.write(artifacts / "cases.jsonl", "cases.jsonl")
        archive.write(artifacts / "conformance.jsonl", "conformance.jsonl")
        for directory in ("inputs", "reference"):
            for path in sorted((artifacts / directory).rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(artifacts))
        for path in sorted(results.glob("*.json")):
            archive.write(path, "results/" + path.name)
        archive.write(artifacts / "field_lengths.json", "field_lengths.json")
        archive.write(artifacts / "tnved_named_types.json", "tnved_named_types.json")
    with zipfile.ZipFile(
        destination / "models_and_tools.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3
    ) as archive:
        for task in TASKS:
            if task.check_id not in RETAINED_MODEL_TASKS:
                continue
            path = artifacts / "models" / task.check_id / "model.joblib"
            archive.write(path, path.relative_to(artifacts))
        for path in Path(__file__).parent.iterdir():
            if path.is_file() and (path.suffix == ".py" or path.name in ("pyproject.toml", "uv.lock", "README.md")):
                archive.write(path, "carat/model/training/synthetic_checks/" + path.name)
        repository = Path(__file__).resolve().parents[3]
        if (repository / "LICENSE").is_file():
            archive.write(repository / "LICENSE", "carat/LICENSE")
        algorithm_files = subprocess.check_output(
            ["git", "-C", str(repository), "ls-files", "algorithms"],
            text=True,
        ).splitlines()
        for relative in algorithm_files:
            path = repository / relative
            if path.is_file():
                archive.write(path, "carat/" + relative)
        for path in (repository / "algorithms" / "weights" / "perfume-type-classifier").glob("model.json*"):
            archive.write(path, "carat/algorithms/weights/perfume-type-classifier/" + path.name)
    repository = Path(__file__).resolve().parents[3]
    changed = subprocess.check_output(
        [
            "git",
            "-C",
            str(repository),
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            "model/.gitignore",
            "model/training/synthetic_checks",
        ],
        text=True,
    ).splitlines()
    write_json(
        destination / "repository_changes.json",
        {"base": "308bde5", "files": changed, "production_changes": False, "committed": False, "pushed": False},
    )
    patch = subprocess.check_output(["git", "-C", str(repository), "diff", "--", "model/.gitignore"])
    patch_files = list(Path(__file__).parent.iterdir())
    for path in sorted(patch_files):
        if not path.is_file() or any(part.startswith(".") for part in path.relative_to(Path(__file__).parent).parts):
            continue
        if path.suffix not in (".py", ".md", ".toml", ".json") and path.name != "uv.lock":
            continue
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(repository).as_posix()
        addition = subprocess.run(
            ["git", "-C", str(repository), "diff", "--no-index", "--", "/dev/null", relative],
            capture_output=True,
            check=False,
        )
        if addition.returncode not in (0, 1):
            raise RuntimeError(f"Cannot export patch for {relative}")
        patch += addition.stdout
    (destination / "repository_changes.patch").write_bytes(patch)
    for archive in (dataset_zip, destination / "models_and_tools.zip"):
        with zipfile.ZipFile(archive) as check:
            if check.testzip() is not None:
                raise ValueError("Archive integrity check failed")
    checksums = {
        path.name: {"bytes": path.stat().st_size, "sha256": digest(path)}
        for path in destination.iterdir()
        if path.is_file() and path.name != "checksums.json"
    }
    write_json(destination / "checksums.json", checksums)
    return integrity


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "artifacts" / "synthetic_checks" / "results",
    )
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    logger.info(
        "%s", json.dumps(build(args.artifacts_dir, args.results_dir, args.destination), ensure_ascii=False, indent=2)
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
