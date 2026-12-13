"""Independent controlled labels and a portable multi-check benchmark schema."""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import random
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from controls import balance_counterfactuals
from data import normalized, write_json

logger = logging.getLogger(__name__)


TYPES = ("ДУХИ", "ПАРФЮМЕРНАЯ ВОДА", "ТУАЛЕТНАЯ ВОДА", "ОДЕКОЛОН", "ДУШИСТАЯ ВОДА", "СПРЕЙ ДЛЯ ТЕЛА")
ALIASES = (
    ("Духи", "Parfum"),
    ("Парфюмерная вода", "Eau de parfum", "EDP"),
    ("Туалетная вода", "Eau de toilette", "EDT"),
    ("Одеколон", "Eau de cologne", "EDC"),
    ("Душистая вода",),
    ("Спрей для тела", "Body mist"),
)
FORBIDDEN = ("Без бренда", "Нет", "Отсутствует", "Не указан", "No name", "б/н")


@dataclass(frozen=True)
class Task:
    check_id: str
    requirement: str
    implemented: bool
    scope: str
    policy: str = "controlled_synthetic"


TASKS = (
    Task("gtin_format", "R8", True, "GTIN length/ASCII/checksum"),
    Task(
        "brand_value",
        "R4",
        True,
        "Configured forbidden placeholders; canonical no-trademark value remains allowed",
        policy="explicit_experiment_config",
    ),
    Task("perfumery_type", "R3", True, "Declared perfume type versus explicit name type"),
    Task("volume_vs_name", "R5", True, "Declared volume versus a single controlled name volume"),
    Task("name_composition", "R6", True, "One-word or type-only product names"),
    Task("brand_consistency", "R2", False, "Declared trademark versus controlled brand token in name"),
    Task(
        "tnved_type",
        "R7",
        False,
        "Only type/code pairs explicitly named in the supplied attribute-model dictionary",
        policy="source_named_type_pairs_only",
    ),
    Task(
        "field_limits",
        "R8",
        False,
        "Maximum lengths of all six bounded text fields in supplied Attributes Model.xlsx",
        policy="partial_R8_length_only",
    ),
)


def gs1(payload: str) -> str:
    total = sum(int(char) * (3 if index % 2 == 0 else 1) for index, char in enumerate(payload[::-1]))
    return payload + str((-total) % 10)


def changed_checksum(code: str) -> str:
    return code[:-1] + str((int(code[-1]) + 3) % 10)


def wrong_length(code: str) -> str:
    result = code + "5"
    while len(result) in (8, 12, 13, 14):
        result += "5"
    return result


def positive_card(source: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    brand = str(source.get("brand", "")).strip()
    if not brand or normalized(brand) in {normalized(value) for value in (*FORBIDDEN, "Без товарного знака")}:
        brand = "Carat Atelier"
    family = rng.randrange(len(TYPES))
    amount = rng.choice((5, 10, 15, 30, 50, 75, 100, 125, 150))
    name = (
        f"{rng.choice(ALIASES[family])} {brand} Collection "
        f"{rng.choice(('Rose', 'Amber', 'Noir', 'Jardin', 'Oud'))} {amount} мл"
    )
    return {
        "fullName": name,
        "brand": brand,
        "perfumeryType": TYPES[family],
        "volume": {"value": amount, "unit": "мл"},
        "gtin": gs1("".join(str(rng.randrange(10)) for _ in range(rng.choice((7, 11, 12, 13))))),
        "tnVedCode": "3303",
        "tnVedCode10": "3303001000" if family == 0 else "3303009000",
    }


def challenge_type_name(name: str, family: int) -> str:
    """Split type-marker words internally; training surface noise never inserts separators."""
    alias = next(alias for alias in ALIASES[family] if name.startswith(alias + " "))
    words = alias.split()
    distorted = " ".join(
        word[: len(word) // 2] + "." + word[len(word) // 2 :] if len(word) > 1 else word for word in words
    )
    return distorted + name[len(alias) :]


def make_case(
    task: Task, source: dict[str, Any], seed: int, bad: bool, split: str, artifacts: Path, field_lengths: dict[str, int]
) -> dict[str, Any]:
    rng = random.Random(seed)
    card = positive_card(source, rng)
    case_id = hashlib.sha256(f"case-v2:{task.check_id}:{split}:{seed}:{int(bad)}".encode()).hexdigest()[:32]
    challenge = split == "challenge"
    operation = "consistent_control"
    if task.check_id == "gtin_format":
        if bad:
            operation = "unicode_digit" if challenge else rng.choice(("wrong_checksum", "wrong_length"))
            card["gtin"] = (
                ("０" + card["gtin"][1:])
                if challenge
                else changed_checksum(card["gtin"])
                if operation == "wrong_checksum"
                else wrong_length(card["gtin"])
            )
    elif task.check_id == "brand_value":
        if bad:
            operation = "placeholder_homoglyph" if challenge else "configured_placeholder"
            card["brand"] = rng.choice(FORBIDDEN)
            if challenge:
                card["brand"] = card["brand"].replace("о", "o").replace("а", "a") + "!"
        elif rng.random() < 0.2:
            card["brand"] = "Без товарного знака"
    elif task.check_id == "perfumery_type":
        original = TYPES.index(card["perfumeryType"])
        if challenge:
            card["fullName"] = challenge_type_name(card["fullName"], original)
            operation = "intra_word_separator_control"
        if bad:
            operation = "intra_word_separator_type_swap" if challenge else "declared_type_swap"
            card["perfumeryType"] = rng.choice([value for value in TYPES if value != TYPES[original]])
    elif task.check_id == "volume_vs_name":
        if challenge:
            amount = card["volume"]["value"]
            card["fullName"] = card["fullName"].replace(f"{amount} мл", f"{amount / 1000:g} L")
        if bad:
            operation = "unit_and_volume_swap" if challenge else "declared_volume_swap"
            card["volume"]["value"] *= rng.choice((2, 3, 5))
    elif task.check_id == "name_composition":
        if bad:
            operation = "type_with_volume_only" if challenge else rng.choice(("single_word", "type_only"))
            card["fullName"] = (
                card["perfumeryType"] + " 50 ml"
                if challenge
                else "Rose"
                if operation == "single_word"
                else card["perfumeryType"]
            )
    elif task.check_id == "brand_consistency":
        if challenge:
            card["fullName"] = card["fullName"].replace(card["brand"], card["brand"].upper().replace(" ", "-"))
        if bad:
            operation = "brand_substitution_with_punctuation" if challenge else "brand_substitution"
            card["brand"] = (
                f"{rng.choice(('Aurora', 'Velvet', 'Silver', 'Cedar'))} {rng.choice(('Laboratory', 'House', 'Studio'))}"
            )
    elif task.check_id == "tnved_type":
        mapping = json.loads((artifacts / "tnved_named_types.json").read_text(encoding="utf-8"))
        declared = rng.choice(sorted(mapping))
        family = TYPES.index(declared)
        card["perfumeryType"] = declared
        card["tnVedCode10"] = mapping[declared]
        card["fullName"] = (
            f"{rng.choice(ALIASES[family])} {card['brand']} Collection "
            f"{rng.choice(('Rose', 'Amber', 'Noir', 'Jardin', 'Oud'))} {card['volume']['value']} мл"
        )
        if bad:
            operation = "unsupported_heading" if challenge else "scenario_code_swap"
            card["tnVedCode10"] = (
                "3401300000"
                if challenge
                else rng.choice([code for code in mapping.values() if code != mapping[declared]])
            )
    elif task.check_id == "field_limits":
        card.setdefault("country", ["RU"])
        field = rng.choice(sorted(field_lengths))
        limit = field_lengths[field]
        length = limit + rng.randint(1, 40) if bad else rng.randint(1, limit)
        value = ("Ё" if challenge else "a") * length
        card[field] = [value] if field == "country" else value
        operation = "unicode_overflow" if bad and challenge else "length_overflow" if bad else "within_schema_limits"
    return {
        "case_id": case_id,
        "task": task.check_id,
        "split": split,
        "source_group": source["source_group"],
        "source_created_at": source.get("created_at"),
        "attributes": card,
        "label": int(bad),
        "expected_status": "WARNING" if bad else "PASS",
        "mutation": operation,
        "label_origin": "independent_controlled_construction",
        "policy": task.policy,
        "synthetic": True,
    }


def with_raw_variants(samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if any(sample["split"].endswith("_raw") for sample in samples):
        return samples
    raw_variants: list[dict[str, Any]] = []
    for sample in samples:
        if sample["split"] not in ("train", "validation", "test"):
            continue
        variant = copy.deepcopy(sample)
        variant["split"] += "_raw"
        variant["case_id"] = hashlib.sha256((sample["case_id"] + ":raw").encode()).hexdigest()[:32]
        # Benign input-surface noise preserves the independently constructed defect.
        # Numeric identifiers and their checksum characters are never silently repaired.
        for field in ("fullName", "brand"):
            text = variant["attributes"][field]
            text = text.upper().replace(" ", "  ")
            if field == "fullName":
                text = text.replace("ВОДА", "ВOДА").replace("МЛ", "ml").replace("ДУХИ", "ДYХИ")
            variant["attributes"][field] = text
        # Length-boundary tasks must preserve schema violation labels after whitespace changes.
        if sample["task"] == "field_limits":
            variant["attributes"] = copy.deepcopy(sample["attributes"])
        variant["mutation"] += "+surface_noise"
        raw_variants.append(variant)
    return samples + raw_variants


def generate(
    representatives: list[dict[str, Any]],
    artifacts: Path,
    results: Path,
    train_pairs: int = 600,
    validation_pairs: int = 200,
    test_pairs: int = 500,
    challenge_pairs: int = 200,
    seed: int = 42,
) -> list[dict[str, Any]]:
    field_lengths = json.loads((artifacts / "field_lengths.json").read_text(encoding="utf-8"))
    if not {"fullName", "brand"} <= set(field_lengths):
        raise ValueError("Trusted fullName and brand limits must come from the supplied attribute model")
    groups: dict[str, list[dict[str, Any]]] = {}
    for split in ("train", "validation", "test"):
        part = [row for row in representatives if row["split"] == split]
        random.Random(seed).shuffle(part)
        groups[split] = part
    midpoint = len(groups["test"]) // 2
    groups["challenge"] = groups["test"][midpoint:]
    groups["test"] = groups["test"][:midpoint]
    counts = {"train": train_pairs, "validation": validation_pairs, "test": test_pairs, "challenge": challenge_pairs}
    if any(len(groups[split]) < count for split, count in counts.items()):
        available = [(key, len(groups[key]), count) for key, count in counts.items()]
        raise ValueError(f"Insufficient independent source groups: {available}")
    samples: list[dict[str, Any]] = []
    for task_index, task in enumerate(TASKS):
        for split_index, (split, count) in enumerate(counts.items()):
            for index, source in enumerate(groups[split][:count]):
                case_seed = seed + task_index * 100_000 + split_index * 10_000 + index
                for bad in (False, True):
                    samples.append(make_case(task, source, case_seed, bad, split, artifacts, field_lengths))
        logger.info("Generated %s", task.check_id)
    samples = balance_counterfactuals(samples)
    samples = with_raw_variants(samples)
    # Preserve generator provenance separately from the public input contract.
    dataset = artifacts / "cases.jsonl"
    with dataset.open("w", encoding="utf-8") as target:
        for sample in samples:
            target.write(json.dumps(sample, ensure_ascii=False) + "\n")
    schema = {
        "version": 6,
        "positive_label": "a controlled inconsistency / defect (1)",
        "input_fields": ["attributes"],
        "forbidden_model_inputs": [
            "label",
            "expected_status",
            "mutation",
            "case_id",
            "split",
            "source_group",
            "source_created_at",
            "policy",
        ],
        "splits": counts,
        "rows": len(samples),
        "seed": seed,
        "actual_split_rows": dict(Counter(sample["split"] for sample in samples)),
        "counterfactual_controls": "Brand, type and volume shuffles preserve attribute marginals across labels",
        "raw_variants": (
            "Text-only train_raw/validation_raw/test_raw preserve the source group and independent binary label"
        ),
        "source_groups_disjoint": True,
        "scope": "Text and structured attributes only",
        "tasks": [task.__dict__ for task in TASKS],
    }
    write_json(results / "dataset_manifest.json", schema)
    return samples
