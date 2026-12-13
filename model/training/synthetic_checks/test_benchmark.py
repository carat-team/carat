"""Guardrails against source leakage, accidental label features and misleading scoring."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from controls import derangement
from data import group_and_split
from features import numeric_features, visible_text
from score_predictions import score
from synthesis import ALIASES, TASKS, challenge_type_name, gs1, make_case, with_raw_variants, wrong_length


@pytest.mark.parametrize("name,index", [("Духu Brand", 0), ("Туалетная вoда Brand", 2)])
def test_type_features_do_not_reverse_specific_generator_homoglyphs(tmp_path: Path, name: str, index: int) -> None:
    features = numeric_features({"attributes": {"fullName": name}}, tmp_path)
    assert features[f"name_type_{index}"] == 0


@pytest.mark.parametrize("family,alias", [(i, alias) for i, aliases in enumerate(ALIASES) for alias in aliases])
def test_type_challenge_separators_are_held_out_from_training_noise(tmp_path: Path, family: int, alias: str) -> None:
    name = alias + " Brand 50 мл"
    challenge = challenge_type_name(name, family)
    sample: dict[str, Any] = {
        "case_id": "case",
        "task": "perfumery_type",
        "split": "train",
        "attributes": {"fullName": name, "brand": "Brand"},
        "mutation": "control",
    }
    variants = with_raw_variants([sample])
    assert all("." not in row["attributes"]["fullName"] for row in variants)
    assert "." in challenge
    assert challenge.endswith(" Brand 50 мл")
    features = numeric_features({"attributes": {"fullName": challenge}}, tmp_path)
    assert features[f"name_type_{family}"] == 0


def test_model_selection_keeps_rules_testable_without_training_rule_replacements(tmp_path: Path) -> None:
    from evaluation import run_all
    from selection import MODEL_DECISIONS, RETAINED_MODEL_TASKS

    assert RETAINED_MODEL_TASKS == {"perfumery_type", "volume_vs_name", "brand_consistency"}
    assert {task.check_id for task in TASKS} == set(MODEL_DECISIONS)
    assert len(TASKS) == 8
    with pytest.raises(ValueError, match="restricted"):
        run_all([], tmp_path, tmp_path, tmp_path, only_tasks={"gtin_format"})


def test_transitive_product_and_name_duplicates_cannot_cross_splits() -> None:
    rows = [
        {"source_row": 2, "gtin": "01", "full_name": "Rose A", "created_at": "2020-01-01"},
        {"source_row": 3, "gtin": "01", "full_name": "Rose B", "created_at": "2026-03-01"},
        {"source_row": 4, "gtin": "02", "full_name": "ROSE B", "created_at": "2026-04-01"},
        {"source_row": 5, "gtin": "03", "full_name": "Amber C", "created_at": "2021-01-01"},
        {"source_row": 6, "gtin": "04", "full_name": "Cedar D", "created_at": "2022-01-01"},
        {"source_row": 7, "gtin": "05", "full_name": "Oud E", "created_at": "2023-01-01"},
        {"source_row": 8, "gtin": "06", "full_name": "Jardin F", "created_at": "2024-01-01"},
    ]
    representatives = group_and_split(rows)
    assert rows[0]["source_group"] == rows[1]["source_group"] == rows[2]["source_group"]
    assert rows[0]["split"] == rows[1]["split"] == rows[2]["split"]
    dates = {
        split: [row["created_at"] for row in representatives if row["split"] == split]
        for split in ("train", "validation", "test")
    }
    assert max(dates["train"]) < min(dates["validation"])
    assert max(dates["validation"]) < min(dates["test"])


def test_features_ignore_label_date_and_generator_metadata(tmp_path: Path) -> None:
    sample: dict[str, Any] = {
        "task": "perfumery_type",
        "attributes": {"fullName": "Духи Rose 50 мл", "perfumeryType": "ДУХИ", "brand": "Rose", "gtin": gs1("1234567")},
        "label": 0,
        "source_created_at": "2026-01-01",
        "mutation": "clean",
        "split": "train",
    }
    modified = copy.deepcopy(sample)
    modified.update(
        label=1, source_created_at="1999-01-01", mutation="wrong_type", split="test", expected_status="WARNING"
    )
    assert numeric_features(sample, tmp_path) == numeric_features(modified, tmp_path)
    assert visible_text(sample) == visible_text(modified)


def test_generator_is_deterministic_and_does_not_mutate_source(tmp_path: Path) -> None:
    source = {"source_group": "seed-group", "brand": "Rose Atelier", "created_at": "2020-01-01"}
    before = dict(source)
    task = next(task for task in TASKS if task.check_id == "perfumery_type")
    case = make_case(task, source, 42, True, "test", tmp_path, {"fullName": 250, "brand": 200})
    repeated = make_case(task, source, 42, True, "test", tmp_path, {"fullName": 250, "brand": 200})
    assert case == repeated
    assert source == before
    assert case["label"] == 1
    assert case["label_origin"] == "independent_controlled_construction"


@pytest.mark.parametrize("bad", [False, True])
def test_field_length_boundaries_come_from_schema(tmp_path: Path, bad: bool) -> None:
    task = next(task for task in TASKS if task.check_id == "field_limits")
    case = make_case(
        task, {"source_group": "x", "brand": "Brand"}, 9, bad, "challenge", tmp_path, {"fullName": 250, "brand": 200}
    )
    attrs = case["attributes"]
    violated = len(attrs["fullName"]) > 250 or len(attrs["brand"]) > 200
    assert violated is bad


def test_evaluator_rejects_missing_and_duplicate_case_predictions() -> None:
    cases = [{"case_id": "case", "task": "gtin_format", "split": "test", "label": 1, "source_group": "g"}]
    with pytest.raises(ValueError, match="Missing predictions"):
        score(cases, [], "gtin_format", "test", 0.5)
    with pytest.raises(ValueError, match="Duplicate"):
        score(cases, [{"case_id": "case", "score": 1.0}] * 2, "gtin_format", "test", 0.5)


@pytest.mark.parametrize("bad", [False, True])
def test_tnved_generation_uses_only_explicitly_named_source_pairs(tmp_path: Path, bad: bool) -> None:
    import json

    mapping = {"ДУХИ": "3303001000", "ТУАЛЕТНАЯ ВОДА": "3303009000"}
    (tmp_path / "tnved_named_types.json").write_text(json.dumps(mapping), encoding="utf-8")
    task = next(task for task in TASKS if task.check_id == "tnved_type")
    case = make_case(
        task, {"source_group": "g", "brand": "Brand"}, 42, bad, "test", tmp_path, {"fullName": 250, "brand": 200}
    )
    attributes = case["attributes"]
    assert attributes["perfumeryType"] in mapping
    assert (attributes["tnVedCode10"] != mapping[attributes["perfumeryType"]]) is bad


def test_counterfactual_shuffle_preserves_attribute_distribution() -> None:
    from collections import Counter

    values = ["A", "A", "B", "B", "C", "D"]
    shuffled = derangement(values)
    assert Counter(values) == Counter(shuffled)
    assert all(first != second for first, second in zip(values, shuffled, strict=True))


@pytest.mark.parametrize("length", [8, 12, 13, 14])
def test_wrong_length_generator_never_produces_another_valid_gs1_length(length: int) -> None:
    original = gs1("1" * (length - 1))
    assert len(wrong_length(original)) not in (8, 12, 13, 14)


def test_algorithm_abstentions_are_reported_separately() -> None:
    cases = [
        {"case_id": "good", "task": "perfumery_type", "split": "test", "label": 0, "source_group": "g"},
        {"case_id": "bad", "task": "perfumery_type", "split": "test", "label": 1, "source_group": "g"},
    ]
    predictions = [{"case_id": case["case_id"], "status": "NOT_CHECKED"} for case in cases]
    result = score(cases, predictions, "perfumery_type", "test", 0.5)
    assert result["decided_coverage"] == 0
    assert result["decided_only"] is None
    assert result["warning_detection_on_all"]["recall"] == 0
