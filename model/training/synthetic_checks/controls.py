"""Balance counterfactual attribute marginals without using any reference-check outputs."""

from __future__ import annotations

from collections import Counter
from typing import Any

from data import normalized


def derangement(values: list[str]) -> list[str]:
    keys = [normalized(value) for value in values]
    maximum = max(Counter(keys).values())
    if maximum > len(values) // 2:
        raise ValueError("An attribute dominates the sample; a balanced mismatch cannot be constructed")
    order = sorted(range(len(values)), key=lambda index: keys[index])
    output = [""] * len(values)
    for rank, index in enumerate(order):
        output[index] = values[order[(rank + maximum) % len(order)]]
    if any(normalized(first) == normalized(second) for first, second in zip(values, output, strict=True)):
        raise ValueError("Counterfactual shuffle did not change every attribute")
    return output


def balance_counterfactuals(samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for task in ("brand_consistency", "volume_vs_name", "perfumery_type"):
        for split in sorted({sample["split"] for sample in samples}):
            positive = [
                sample
                for sample in samples
                if sample["task"] == task and sample["split"] == split and sample["label"] == 0
            ]
            negative = [
                sample
                for sample in samples
                if sample["task"] == task and sample["split"] == split and sample["label"] == 1
            ]
            if not positive:
                continue
            if len(positive) != len(negative):
                raise ValueError("Counterfactual pairs are incomplete")
            field = (
                "brand" if task == "brand_consistency" else "perfumeryType" if task == "perfumery_type" else "volume"
            )
            values = [
                str(sample["attributes"][field]["value"]) if field == "volume" else sample["attributes"][field]
                for sample in positive
            ]
            shuffled = derangement(values)
            for sample, value in zip(negative, shuffled, strict=True):
                if field == "volume":
                    number = float(value)
                    sample["attributes"][field]["value"] = int(number) if number.is_integer() else number
                else:
                    sample["attributes"][field] = value
    return samples
