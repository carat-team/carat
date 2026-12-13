from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import pytest
from research import (
    baseline_check,
    confirmed_mask,
    conservative_check,
    dataframe_sha256,
    mass_analysis_table,
    mass_scope_mask,
    metrics_from_counts,
    preliminary_quality_from_labels,
    preserve_or_write_labels,
    quality_from_labels,
    read_label_dataset,
    validate_label_dataset,
)


def test_baseline_scalar_match_and_mismatch() -> None:
    match = baseline_check("Духи 0,05 л", 50, "мл")
    mismatch = baseline_check("Духи 30 ml", 50, "мл")

    assert (match["status"], match["rule"]) == ("PASS", "BASELINE_MATCH")
    assert (mismatch["status"], mismatch["rule"]) == ("WARNING", "BASELINE_MISMATCH")


def test_baseline_abstains_on_sets_mass_and_missing_volume() -> None:
    set_result = baseline_check("Набор 4 x 5 мл", 20, "мл")
    mass_result = baseline_check("Духи 5 г", 5, "мл")
    missing_result = baseline_check("Духи Chanel No 5", 50, "мл")

    assert (set_result["status"], set_result["rule"]) == ("REVIEW", "BASELINE_SET")
    assert (mass_result["status"], mass_result["rule"]) == (
        "REVIEW",
        "BASELINE_MASS_ONLY",
    )
    assert (missing_result["status"], missing_result["rule"]) == (
        "NOT_CHECKED",
        "BASELINE_VOLUME_NOT_FOUND",
    )


def test_conservative_policy_routes_calculated_sets_to_review() -> None:
    set_result = conservative_check("Набор 4 x 5 мл", 20, "мл")
    scalar_result = conservative_check("Духи 50 мл", 50, "мл")

    assert (set_result["status"], set_result["rule"]) == (
        "REVIEW",
        "RESEARCH_SET_SEMANTICS_UNCLEAR",
    )
    assert (scalar_result["status"], scalar_result["rule"]) == ("PASS", "VOLUME_MATCH")


def test_metrics_have_explicit_undefined_case() -> None:
    empty = metrics_from_counts(0, 0, 0, 5)
    missed = metrics_from_counts(0, 0, 2, 3)

    assert math.isnan(empty["precision"])
    assert math.isnan(empty["recall"])
    assert math.isnan(empty["f1"])
    assert math.isnan(missed["precision"])
    assert missed["recall"] == 0.0
    assert missed["f1"] == 0.0


def test_quality_keeps_validation_and_test_separate() -> None:
    labels = pd.DataFrame(
        [
            {
                "sample_id": "validation-example",
                "gold_label": "contradiction",
                "human_confirmed": "True",
            },
            {
                "sample_id": "test-example",
                "gold_label": "consistent",
                "human_confirmed": "True",
            },
        ]
    )
    predictions = pd.DataFrame(
        [
            {
                "sample_id": "validation-example",
                "split": "validation",
                "baseline_status": "WARNING",
                "current_status": "WARNING",
                "conservative_status": "WARNING",
            },
            {
                "sample_id": "test-example",
                "split": "test",
                "baseline_status": "PASS",
                "current_status": "PASS",
                "conservative_status": "PASS",
            },
        ]
    )

    quality = quality_from_labels(labels, predictions)

    assert set(quality["split"]) == {"validation", "test"}
    assert set(quality.groupby("split")["n"].first()) == {1}


def test_preliminary_quality_is_separate_from_final_quality() -> None:
    labels = pd.DataFrame(
        [
            {
                "sample_id": "preliminary",
                "gold_label": "contradiction",
                "human_confirmed": "False",
                "source_name": "Духи 30 мл",
                "source_declared_unit": "мл",
            }
        ]
    )
    predictions = pd.DataFrame(
        [
            {
                "sample_id": "preliminary",
                "split": "validation",
                "baseline_status": "WARNING",
                "current_status": "WARNING",
                "conservative_status": "WARNING",
            }
        ]
    )

    assert quality_from_labels(labels, predictions).empty
    preliminary = preliminary_quality_from_labels(labels, predictions)
    assert set(preliminary["evaluation_kind"]) == {"ai_proposed_unconfirmed"}
    assert set(preliminary["split"]) == {"validation"}
    assert set(preliminary["scope_policy"]) == {"volume_only_excludes_mass"}


def test_mass_rows_are_excluded_from_quality_and_reported_separately() -> None:
    labels = pd.DataFrame(
        [
            {
                "sample_id": "mass",
                "gold_label": "consistent",
                "human_confirmed": "True",
                "source_name": "Твердые духи 5 г",
                "source_declared_unit": "г",
            }
        ]
    )
    predictions = pd.DataFrame(
        [
            {
                "sample_id": "mass",
                "split": "test",
                "baseline_status": "PASS",
                "current_status": "PASS",
                "conservative_status": "PASS",
            }
        ]
    )

    assert mass_scope_mask(labels).tolist() == [True]
    quality = quality_from_labels(labels, predictions)
    assert quality.empty
    mass_analysis = mass_analysis_table(labels, predictions)
    assert mass_analysis.iloc[0]["rows"] == 1
    assert mass_analysis.iloc[0]["consistent"] == 1
    assert mass_analysis.iloc[0]["PASS"] == 1


def test_validate_label_dataset_checks_identity_and_split_groups() -> None:
    labels = pd.DataFrame(
        [
            {
                "sample_id": "one",
                "excel_row": "2",
                "Код товара": "1",
                "source_name": "Духи 5 мл",
                "source_declared_value": "5",
                "source_declared_unit": "мл",
                "gold_label": "consistent",
                "gold_comment": "Объёмы совпадают.",
                "human_confirmed": "False",
                "reviewer": "",
                "reviewed_at": "",
            }
        ]
    )
    predictions = pd.DataFrame(
        [
            {
                "sample_id": "one",
                "split": "validation",
                "split_group": "group-one",
                "stratum": "ordinary",
            }
        ]
    )

    audit = validate_label_dataset(labels, labels.copy(), predictions)

    assert confirmed_mask(labels).tolist() == [False]
    assert int(audit.loc[audit["check"] == "invalid_labels", "count"].iloc[0]) == 0
    assert int(audit.loc[audit["check"] == "split_group_overlap", "count"].iloc[0]) == 0


def test_existing_labels_are_not_overwritten(tmp_path: Path) -> None:
    template = pd.DataFrame(
        [
            {
                "sample_id": "one",
                "excel_row": "2",
                "Код товара": "1",
                "source_name": "Духи 5 мл",
                "source_declared_value": "5",
                "source_declared_unit": "мл",
                "gold_label": "",
                "gold_comment": "",
                "human_confirmed": "",
                "reviewer": "",
                "reviewed_at": "",
            }
        ]
    )
    existing = template.copy()
    existing.loc[0, "gold_label"] = "consistent"
    existing.loc[0, "gold_comment"] = "Объёмы совпадают."
    existing.loc[0, "human_confirmed"] = "False"
    labels_path = tmp_path / "manual_labels.csv"
    existing.to_csv(labels_path, index=False, encoding="utf-8-sig")
    before = labels_path.read_bytes()

    loaded = preserve_or_write_labels(template, labels_path)

    assert labels_path.read_bytes() == before
    assert loaded.loc[0, "gold_label"] == "consistent"


def test_reproduction_helpers_require_labels_and_stabilize_split(
    tmp_path: Path,
) -> None:
    missing_path = tmp_path / "missing.csv"
    with pytest.raises(FileNotFoundError):
        read_label_dataset(missing_path)

    split = pd.DataFrame(
        [
            {"sample_id": "two", "split": "test", "split_group": "b"},
            {"sample_id": "one", "split": "validation", "split_group": "a"},
        ]
    )
    reordered = split.iloc[::-1].reset_index(drop=True)

    assert dataframe_sha256(split, list(split.columns)) == dataframe_sha256(
        reordered, list(reordered.columns)
    )
