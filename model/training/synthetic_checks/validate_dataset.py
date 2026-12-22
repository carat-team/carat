"""Independent checks of frozen labels, marginals and public-identifier hygiene."""

from __future__ import annotations

import argparse
import json
import logging
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, cast

from data import normalized, write_json

logger = logging.getLogger(__name__)


def gs1_valid(code: str) -> bool:
    if not re.fullmatch(r"(?:[0-9]{8}|[0-9]{12,14})", code):
        return False
    return sum(int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(code[::-1])) % 10 == 0


def violates_lengths(attributes: dict[str, Any], field_lengths: dict[str, int]) -> bool:
    for field, limit in field_lengths.items():
        value = attributes.get(field)
        values: list[Any] = cast(list[Any], value) if isinstance(value, list) else [value]
        if any(len(str(item or "")) > limit for item in values):
            return True
    return False


def validate(
    samples: list[dict[str, Any]], field_lengths: dict[str, int], named_types: dict[str, str] | None = None
) -> dict[str, Any]:
    errors: Counter[str] = Counter()
    groups: dict[str, set[str]] = defaultdict(set)
    ids: set[str] = set()
    for sample in samples:
        case_id = sample["case_id"]
        if case_id in ids or not re.fullmatch("[0-9a-f]{32}", case_id):
            errors["duplicate_or_nonopaque_id"] += 1
        ids.add(case_id)
        groups[sample["source_group"]].add(sample["split"].removesuffix("_raw"))
        attributes = sample["attributes"]
        if sample["task"] == "gtin_format":
            if sample["label"] != int(not gs1_valid(attributes["gtin"])):
                errors["gtin_label"] += 1
        if sample["task"] == "field_limits":
            violation = violates_lengths(attributes, field_lengths)
            if sample["label"] != int(violation):
                errors["field_length_label"] += 1
        if sample["task"] == "tnved_type" and named_types:
            declared = attributes["perfumeryType"]
            if declared not in named_types or sample["label"] != int(
                attributes["tnVedCode10"] != named_types[declared]
            ):
                errors["tnved_named_pair_label"] += 1
    errors["source_group_overlap"] = sum(len(roles) > 1 for roles in groups.values())
    for task, field in (
        ("brand_consistency", "brand"),
        ("perfumery_type", "perfumeryType"),
        ("volume_vs_name", "volume"),
    ):
        for split in {sample["split"] for sample in samples}:
            part = [sample for sample in samples if sample["task"] == task and sample["split"] == split]
            counts: list[Counter[str]] = []
            for label in (0, 1):
                values = [sample["attributes"][field] for sample in part if sample["label"] == label]
                counts.append(
                    Counter(str(float(value["value"])) if field == "volume" else normalized(value) for value in values)
                )
            if counts[0] != counts[1]:
                errors[f"attribute_marginal_{task}_{split}"] += 1
    nonzero = {key: value for key, value in errors.items() if value}
    if nonzero:
        raise ValueError(f"Frozen dataset validation failed: {nonzero}")
    return {
        "validated_rows": len(samples),
        "label_errors": 0,
        "id_or_path_leaks": 0,
        "source_group_overlap": 0,
        "counterfactual_marginal_mismatches": 0,
        "limits": (
            "Verifies controlled construction, not expert correctness of every business policy "
            "or real-world representativeness"
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    samples = [
        json.loads(line) for line in (args.artifacts_dir / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    schema = json.loads((args.artifacts_dir / "field_lengths.json").read_text(encoding="utf-8"))
    named_types = json.loads((args.artifacts_dir / "tnved_named_types.json").read_text(encoding="utf-8"))
    result = validate(samples, schema, named_types)
    write_json(args.output, result)
    logger.info("%s", json.dumps(result, indent=2))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
