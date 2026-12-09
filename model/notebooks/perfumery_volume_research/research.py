"""Reproducible helpers for the perfumery volume research notebook."""

from __future__ import annotations

import hashlib
import math
import re
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from carat_algorithms.text.volume.checker import check_volume
from carat_algorithms.text.volume.config import UNITS
from carat_algorithms.text.volume.parsing import (
    extract_amounts,
    formatted,
    number,
    text,
)

NAME_COLUMN = "Полное наименование товара (2478)"
VALUE_COLUMN = "Заявленный объем (2716)"
UNIT_COLUMN = "Тип (2716)"
PRODUCT_CODE_COLUMN = "Код товара"
SEED = 2716

VOLUME_UNIT_PATTERN = "|".join(
    re.escape(unit)
    for unit, (dimension, _factor, _normalized) in UNITS.items()
    if dimension == "volume"
)
SIMPLE_AMOUNT = re.compile(
    rf"(?<![\d.,])(?P<value>\d+(?:[.,]\d+)?)\s*(?P<unit>{VOLUME_UNIT_PATTERN})(?!\w)",
    re.IGNORECASE,
)
SET_MARKER = re.compile(
    r"\b(?:набор\w*|комплект\w*|set|kit|pack|шт\.?|штук\w*|pcs?)\b|\d\s*[xх×*]\s*\d",
    re.IGNORECASE,
)
MASS_AMOUNT = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:мг|mg|г|гр|g|кг|kg)(?!\w)", re.IGNORECASE
)
NUMBER = re.compile(r"\d")

AUTO_STATUSES = {"PASS", "WARNING"}
POSITIVE_STATUS = "WARNING"
ALLOWED_LABELS = {"contradiction", "consistent", "ambiguous", "insufficient_data"}
LABEL_COLUMNS = [
    "sample_id",
    "excel_row",
    PRODUCT_CODE_COLUMN,
    "source_name",
    "source_declared_value",
    "source_declared_unit",
    "gold_label",
    "gold_comment",
    "human_confirmed",
    "reviewer",
    "reviewed_at",
]
LABEL_SOURCE_COLUMNS = LABEL_COLUMNS[:6]
TRUE_VALUES = {"true", "1", "yes", "да"}
FALSE_VALUES = {"false", "0", "no", "нет"}


def source_sha256(path: Path) -> str:
    """Return the SHA-256 digest of a source file."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dataframe_sha256(frame: pd.DataFrame, columns: list[str]) -> str:
    """Return a stable SHA-256 digest for selected table columns."""
    canonical = (
        frame.loc[:, columns]
        .sort_values(columns, kind="stable")
        .to_csv(index=False, lineterminator="\n")
        .encode("utf-8")
    )
    return hashlib.sha256(canonical).hexdigest()


def read_label_dataset(path: Path) -> pd.DataFrame:
    """Read an existing label dataset without creating or changing it."""
    if not path.is_file():
        raise FileNotFoundError(f"Файл разметки не найден: {path}")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def read_catalog(path: Path) -> pd.DataFrame:
    """Read the source workbook without changing it and retain Excel row numbers."""
    frame = pd.read_excel(path, dtype=object)
    required = {NAME_COLUMN, VALUE_COLUMN, UNIT_COLUMN, PRODUCT_CODE_COLUMN}
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise ValueError(f"В XLSX отсутствуют обязательные столбцы: {missing}")
    frame.insert(0, "excel_row", np.arange(2, len(frame) + 2, dtype=int))
    return frame


def _result(status: str, rule: str, message: str) -> dict[str, str]:
    return {"status": status, "rule": rule, "message": message}


def baseline_check(
    name: object, declared_value: object, declared_unit: object
) -> dict[str, str]:
    """Compare one explicit scalar volume with the declared scalar attribute."""
    title = text(name)
    raw_value = text(declared_value)
    raw_unit = text(declared_unit).lower().rstrip(".")
    if not title or not raw_value or not raw_unit:
        return _result(
            "NOT_CHECKED",
            "BASELINE_MISSING_INPUT",
            "Нет одного из обязательных входных значений.",
        )
    try:
        declared = number(raw_value)
    except ValueError:
        return _result(
            "REVIEW",
            "BASELINE_INVALID_DECLARED",
            "Атрибут не является положительным скалярным числом.",
        )
    if raw_unit not in UNITS:
        return _result(
            "REVIEW", "BASELINE_UNKNOWN_UNIT", "Единица атрибута не поддерживается."
        )
    declared_dimension, factor, normalized_unit = UNITS[raw_unit]
    declared_normalized = declared * factor
    if SET_MARKER.search(title):
        return _result(
            "REVIEW", "BASELINE_SET", "Есть признаки набора или мультиупаковки."
        )

    amounts: list[tuple[str, Decimal]] = []
    for match in SIMPLE_AMOUNT.finditer(title):
        dimension, amount_factor, _unit = UNITS[match["unit"].lower()]
        normalized = Decimal(match["value"].replace(",", ".")) * amount_factor
        amounts.append((dimension, normalized))
    distinct = set(amounts)
    if not distinct:
        if MASS_AMOUNT.search(title):
            return _result(
                "REVIEW",
                "BASELINE_MASS_ONLY",
                "В названии найдена масса, но не найден объём.",
            )
        return _result(
            "NOT_CHECKED",
            "BASELINE_VOLUME_NOT_FOUND",
            "Явно указанный объём в названии не найден.",
        )
    if len(distinct) != 1:
        return _result(
            "REVIEW",
            "BASELINE_MULTIPLE",
            "В названии найдено несколько разных количеств.",
        )
    detected_dimension, detected = next(iter(distinct))
    if detected_dimension != declared_dimension:
        return _result(
            "REVIEW",
            "BASELINE_DIMENSION",
            "Размерности названия и атрибута различаются.",
        )
    if detected == declared_normalized:
        return _result(
            "PASS",
            "BASELINE_MATCH",
            f"Количество совпадает: {formatted(detected)} {normalized_unit}.",
        )
    return _result(
        "WARNING",
        "BASELINE_MISMATCH",
        f"В названии {formatted(detected)} {normalized_unit}, в атрибуте "
        f"{formatted(declared_normalized)} {normalized_unit}.",
    )


def current_check(
    name: object, declared_value: object, declared_unit: object
) -> dict[str, str]:
    """Run the current project algorithm and return its public fields."""
    finding = check_volume(name, declared_value, declared_unit)
    return {
        "status": str(finding["status"]),
        "rule": str(finding["rule"]),
        "message": str(finding["message"]),
    }


def conservative_check(
    name: object, declared_value: object, declared_unit: object
) -> dict[str, str]:
    """Route calculated set results to review because attribute semantics are not known."""
    finding = current_check(name, declared_value, declared_unit)
    if finding["rule"] in {"VOLUME_SET_MATCH", "VOLUME_SET_MISMATCH"}:
        return _result(
            "REVIEW",
            "RESEARCH_SET_SEMANTICS_UNCLEAR",
            "Состав набора рассчитан, но неизвестно, описывает атрибут один флакон или весь набор.",
        )
    return finding


METHODS: dict[str, Callable[[object, object, object], dict[str, str]]] = {
    "baseline": baseline_check,
    "current": current_check,
    "conservative": conservative_check,
}


def evaluate_method(frame: pd.DataFrame, method_name: str) -> pd.DataFrame:
    """Evaluate one method for every catalog row."""
    method = METHODS[method_name]
    rows = [
        method(name, declared_value, declared_unit)
        for name, declared_value, declared_unit in frame[
            [NAME_COLUMN, VALUE_COLUMN, UNIT_COLUMN]
        ].itertuples(index=False, name=None)
    ]
    result = pd.DataFrame(rows)
    return result.add_prefix(f"{method_name}_")


def evaluate_all(frame: pd.DataFrame) -> pd.DataFrame:
    """Return source identifiers and predictions from every compared method."""
    result = frame[
        ["excel_row", PRODUCT_CODE_COLUMN, NAME_COLUMN, VALUE_COLUMN, UNIT_COLUMN]
    ].copy()
    for method_name in METHODS:
        result = pd.concat([result, evaluate_method(frame, method_name)], axis=1)
    return result


def coverage_table(predictions: pd.DataFrame) -> pd.DataFrame:
    """Summarize automatic decisions, review routing and missing decisions."""
    rows: list[dict[str, Any]] = []
    total = len(predictions)
    for method_name in METHODS:
        status = predictions[f"{method_name}_status"]
        auto_count = int(status.isin(AUTO_STATUSES).sum())
        review_count = int((status == "REVIEW").sum())
        not_checked_count = int((status == "NOT_CHECKED").sum())
        rows.append(
            {
                "method": method_name,
                "rows": total,
                "automatic_decisions": auto_count,
                "automatic_share": auto_count / total if total else math.nan,
                "manual_review": review_count,
                "manual_review_share": review_count / total if total else math.nan,
                "not_checked": not_checked_count,
                "not_checked_share": not_checked_count / total if total else math.nan,
                "warnings": int((status == "WARNING").sum()),
                "passes": int((status == "PASS").sum()),
            }
        )
    return pd.DataFrame(rows)


def audit_catalog(
    frame: pd.DataFrame, predictions: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate source completeness and requested pattern frequencies."""
    names = frame[NAME_COLUMN].map(text)
    values = frame[VALUE_COLUMN].map(text)
    units = frame[UNIT_COLUMN].map(text)
    normalized_key = (
        names.str.casefold()
        + "\x1f"
        + values.str.casefold()
        + "\x1f"
        + units.str.casefold()
    )
    row_audit = pd.DataFrame(
        {
            "has_name": names.ne(""),
            "has_declared_value": values.ne(""),
            "has_declared_unit": units.ne(""),
            "has_ml_cyrillic": names.str.contains(r"\d\s*мл\b", case=False, regex=True),
            "has_ml_latin": names.str.contains(r"\d\s*ml\b", case=False, regex=True),
            "has_l_cyrillic": names.str.contains(r"\d\s*л\b", case=False, regex=True),
            "has_l_latin": names.str.contains(r"\d\s*l\b", case=False, regex=True),
            "has_decimal_comma": names.str.contains(r"\d,\d", regex=True),
            "has_decimal_point": names.str.contains(r"\d\.\d", regex=True),
            "has_set_marker": names.map(lambda value: bool(SET_MARKER.search(value))),
            "has_multiple_amounts": names.map(
                lambda value: len(extract_amounts(value)) > 1
            ),
            "has_mass": names.map(lambda value: bool(MASS_AMOUNT.search(value))),
            "has_number_without_supported_amount": names.map(
                lambda value: (
                    bool(NUMBER.search(value)) and not bool(extract_amounts(value))
                )
            ),
            "invalid_declared": predictions["current_rule"].isin(
                {
                    "VOLUME_INVALID_DECLARED",
                    "VOLUME_UNKNOWN_UNIT",
                    "VOLUME_MISSING_INPUT",
                }
            ),
            "duplicate_group": normalized_key.duplicated(keep=False),
        }
    )
    summary_rows = [
        {"metric": "rows", "count": len(frame)},
        {
            "metric": "unique_product_codes",
            "count": int(frame[PRODUCT_CODE_COLUMN].nunique(dropna=True)),
        },
        {
            "metric": "duplicate_rows_by_inputs",
            "count": int(row_audit["duplicate_group"].sum()),
        },
    ]
    summary_rows.extend(
        {"metric": column, "count": int(row_audit[column].sum())}
        for column in row_audit.columns
        if column != "duplicate_group"
    )
    return row_audit, pd.DataFrame(summary_rows)


def _stable_id(value: str, prefix: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{digest}"


def prepare_manual_sample(
    frame: pd.DataFrame,
    predictions: pd.DataFrame,
    row_audit: pd.DataFrame,
    sample_size: int = 300,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build a deterministic, duplicate-safe sample and a separate prediction table."""
    working = predictions.copy()
    working["source_name"] = working[NAME_COLUMN].map(text)
    working["source_declared_value"] = working[VALUE_COLUMN].map(text)
    working["source_declared_unit"] = working[UNIT_COLUMN].map(text)
    working["group_key"] = (
        working["source_name"].str.casefold()
        + "\x1f"
        + working["source_declared_value"].str.casefold()
        + "\x1f"
        + working["source_declared_unit"].str.casefold()
    )
    working = working.loc[~working["group_key"].duplicated(keep="first")].copy()
    audit_unique = row_audit.loc[working.index]

    stratum = pd.Series("ordinary", index=working.index, dtype=object)
    stratum.loc[working["current_status"] == "WARNING"] = "mismatch_candidate"
    stratum.loc[working["current_status"] == "NOT_CHECKED"] = "not_checked"
    stratum.loc[working["current_status"] == "REVIEW"] = "manual_review"
    stratum.loc[audit_unique["has_mass"]] = "mass"
    stratum.loc[audit_unique["has_multiple_amounts"]] = "multiple_amounts"
    stratum.loc[audit_unique["has_set_marker"]] = "set_or_multipack"
    stratum.loc[audit_unique["invalid_declared"]] = "invalid_declared"
    working["stratum"] = stratum

    quotas = {
        "ordinary": 70,
        "mismatch_candidate": 45,
        "manual_review": 40,
        "not_checked": 35,
        "set_or_multipack": 45,
        "multiple_amounts": 25,
        "mass": 20,
        "invalid_declared": 20,
    }
    selected_parts: list[pd.DataFrame] = []
    for index, (stratum_name, quota) in enumerate(quotas.items()):
        candidates = working.loc[working["stratum"] == stratum_name]
        selected_parts.append(
            candidates.sample(n=min(quota, len(candidates)), random_state=SEED + index)
        )
    selected = pd.concat(selected_parts, ignore_index=False).drop_duplicates(
        "group_key"
    )
    if len(selected) < sample_size:
        remainder = working.loc[~working.index.isin(selected.index)]
        selected = pd.concat(
            [
                selected,
                remainder.sample(
                    n=min(sample_size - len(selected), len(remainder)),
                    random_state=SEED + 99,
                ),
            ]
        )
    selected = selected.head(sample_size).sort_values(["stratum", "group_key"]).copy()
    selected["sample_id"] = selected["group_key"].map(
        lambda value: _stable_id(value, "vol")
    )
    selected["split_group"] = selected["group_key"].map(
        lambda value: _stable_id(value, "grp")
    )
    selected["split"] = selected["split_group"].map(
        lambda value: (
            "test"
            if int(hashlib.sha256(f"{SEED}:{value}".encode()).hexdigest()[:8], 16) % 10
            < 3
            else "validation"
        )
    )
    assert selected["sample_id"].is_unique
    assert not set(
        selected.loc[selected["split"] == "validation", "split_group"]
    ).intersection(set(selected.loc[selected["split"] == "test", "split_group"]))

    labels = selected[
        [
            "sample_id",
            "excel_row",
            PRODUCT_CODE_COLUMN,
            "source_name",
            "source_declared_value",
            "source_declared_unit",
        ]
    ].copy()
    labels["gold_label"] = ""
    labels["gold_comment"] = ""
    labels["human_confirmed"] = ""
    labels["reviewer"] = ""
    labels["reviewed_at"] = ""

    prediction_columns = [
        "sample_id",
        "split_group",
        "split",
        "stratum",
        "group_key",
        *[
            f"{method}_{field}"
            for method in METHODS
            for field in ("status", "rule", "message")
        ],
    ]
    return labels.reset_index(drop=True), selected[prediction_columns].reset_index(
        drop=True
    )


def preserve_or_write_labels(labels: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Create a label template once and never overwrite existing manual decisions."""
    if not path.exists():
        labels.to_csv(path, index=False, encoding="utf-8-sig")
        return labels
    existing = pd.read_csv(path, dtype=str, keep_default_na=False)
    expected = (
        labels[LABEL_SOURCE_COLUMNS]
        .fillna("")
        .astype(str)
        .sort_values("sample_id")
        .reset_index(drop=True)
    )
    actual = (
        existing[LABEL_SOURCE_COLUMNS]
        .fillna("")
        .astype(str)
        .sort_values("sample_id")
        .reset_index(drop=True)
    )
    if not expected.equals(actual):
        raise ValueError(
            "Существующая ручная разметка не соответствует воспроизводимой исходной выборке."
        )
    return existing


def confirmed_mask(labels: pd.DataFrame) -> pd.Series:
    """Return rows explicitly confirmed by a human reviewer."""
    return (
        labels["human_confirmed"]
        .astype(str)
        .str.strip()
        .str.casefold()
        .isin(TRUE_VALUES)
    )


def mass_scope_mask(labels: pd.DataFrame) -> pd.Series:
    """Return rows that contain mass and are outside this volume-only study."""
    names = (
        labels.get("source_name", pd.Series("", index=labels.index))
        .fillna("")
        .astype(str)
    )
    units = (
        labels.get("source_declared_unit", pd.Series("", index=labels.index))
        .fillna("")
        .astype(str)
    )
    normalized_units = units.str.strip().str.casefold().str.rstrip(".")
    mass_units = {
        unit
        for unit, (dimension, _factor, _normalized) in UNITS.items()
        if dimension == "mass"
    }
    return (
        names.map(lambda value: bool(MASS_AMOUNT.search(value)))
        | normalized_units.isin(mass_units)
    ).astype(bool)


def validate_label_dataset(
    labels: pd.DataFrame,
    expected_labels: pd.DataFrame,
    prediction_table: pd.DataFrame,
) -> pd.DataFrame:
    """Validate label structure and source identity without modifying the labels."""
    if list(labels.columns) != LABEL_COLUMNS:
        raise ValueError(
            f"Столбцы разметки не соответствуют ожидаемой схеме: {list(labels.columns)}"
        )
    if labels["sample_id"].duplicated().any():
        raise ValueError("В разметке есть повторяющиеся sample_id.")
    if prediction_table["sample_id"].duplicated().any():
        raise ValueError("В таблице предсказаний есть повторяющиеся sample_id.")
    if set(labels["sample_id"]) != set(prediction_table["sample_id"]):
        raise ValueError(
            "Наборы sample_id в разметке и таблице предсказаний различаются."
        )

    expected_source = (
        expected_labels[LABEL_SOURCE_COLUMNS]
        .fillna("")
        .astype(str)
        .sort_values("sample_id")
        .reset_index(drop=True)
    )
    actual_source = (
        labels[LABEL_SOURCE_COLUMNS]
        .fillna("")
        .astype(str)
        .sort_values("sample_id")
        .reset_index(drop=True)
    )
    if not expected_source.equals(actual_source):
        raise ValueError(
            "Исходные поля разметки не соответствуют воспроизводимой выборке."
        )

    normalized_labels = labels["gold_label"].astype(str).str.strip().str.casefold()
    confirmations = labels["human_confirmed"].astype(str).str.strip().str.casefold()
    invalid_labels = ~normalized_labels.isin(ALLOWED_LABELS)
    invalid_confirmations = ~confirmations.isin(TRUE_VALUES | FALSE_VALUES)
    split_table = labels[["sample_id"]].merge(
        prediction_table[["sample_id", "split", "split_group", "stratum"]],
        on="sample_id",
        validate="one_to_one",
    )
    validation_groups = set(
        split_table.loc[split_table["split"] == "validation", "split_group"]
    )
    test_groups = set(split_table.loc[split_table["split"] == "test", "split_group"])
    mass_rows = mass_scope_mask(labels)

    checks = [
        ("rows", len(labels)),
        ("unique_sample_ids", int(labels["sample_id"].nunique())),
        ("invalid_labels", int(invalid_labels.sum())),
        (
            "blank_comments",
            int(labels["gold_comment"].astype(str).str.strip().eq("").sum()),
        ),
        ("human_confirmed_true", int(confirmations.isin(TRUE_VALUES).sum())),
        ("human_confirmed_false", int(confirmations.isin(FALSE_VALUES).sum())),
        ("invalid_human_confirmed", int(invalid_confirmations.sum())),
        ("validation_rows", int((split_table["split"] == "validation").sum())),
        ("test_rows", int((split_table["split"] == "test").sum())),
        ("split_group_overlap", len(validation_groups & test_groups)),
        ("mass_scope_rows", int(mass_rows.sum())),
        (
            "mass_scope_binary_labels",
            int(
                (
                    mass_rows & normalized_labels.isin({"contradiction", "consistent"})
                ).sum()
            ),
        ),
    ]
    return pd.DataFrame(checks, columns=["check", "count"])


def label_review_table(
    labels: pd.DataFrame, prediction_table: pd.DataFrame
) -> pd.DataFrame:
    """Return preliminary labels with split and explicit review flags."""
    review = labels.merge(
        prediction_table[["sample_id", "split", "stratum"]],
        on="sample_id",
        validate="one_to_one",
    )
    review["is_mass_scope"] = mass_scope_mask(review)
    review["volume_scope"] = np.where(
        review["is_mass_scope"], "outside_mass", "in_scope"
    )
    review["needs_review"] = (
        review["gold_label"].eq("ambiguous") | review["is_mass_scope"]
    )
    return review


def benchmark_methods(
    frame: pd.DataFrame, repeats: int = 5, batch_size: int = 10_000
) -> pd.DataFrame:
    """Measure each method on the same prepared rows."""
    batch = frame.head(min(batch_size, len(frame)))
    rows: list[dict[str, Any]] = []
    for method_name, method in METHODS.items():
        for repeat in range(repeats):
            started = time.perf_counter()
            for name, declared_value, declared_unit in batch[
                [NAME_COLUMN, VALUE_COLUMN, UNIT_COLUMN]
            ].itertuples(index=False, name=None):
                method(name, declared_value, declared_unit)
            elapsed = time.perf_counter() - started
            rows.append(
                {
                    "method": method_name,
                    "repeat": repeat + 1,
                    "processed_rows": len(batch),
                    "seconds": elapsed,
                    "milliseconds_per_row": elapsed * 1000 / len(batch),
                }
            )
    return pd.DataFrame(rows)


def metrics_from_counts(tp: int, fp: int, fn: int, tn: int) -> dict[str, float]:
    """Calculate binary metrics with explicit undefined values."""
    precision = tp / (tp + fp) if tp + fp else math.nan
    recall = tp / (tp + fn) if tp + fn else math.nan
    denominator = 2 * tp + fp + fn
    f1 = 2 * tp / denominator if denominator else math.nan
    return {"precision": precision, "recall": recall, "f1": f1}


def wilson_interval(
    successes: int, total: int, z: float = 1.959963984540054
) -> tuple[float, float] | None:
    """Return a two-sided 95% Wilson interval or None for a zero denominator."""
    if total == 0:
        return None
    proportion = successes / total
    denominator = 1 + z**2 / total
    center = (proportion + z**2 / (2 * total)) / denominator
    half_width = (
        z
        * math.sqrt(proportion * (1 - proportion) / total + z**2 / (4 * total**2))
        / denominator
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


def _quality_from_subset(
    labels: pd.DataFrame,
    prediction_table: pd.DataFrame,
    evaluation_kind: str,
) -> pd.DataFrame:
    """Evaluate binary volume labels by split, excluding mass rows."""
    evaluable_mask = labels["gold_label"].isin(
        {"contradiction", "consistent"}
    ) & ~mass_scope_mask(labels)
    evaluable = labels.loc[evaluable_mask]
    if evaluable.empty:
        return pd.DataFrame()
    merged = evaluable.merge(prediction_table, on="sample_id", validate="one_to_one")
    rows: list[dict[str, Any]] = []
    for split_name in ("validation", "test"):
        split_frame = merged.loc[merged["split"] == split_name]
        if split_frame.empty:
            continue
        for method_name in METHODS:
            truth = split_frame["gold_label"] == "contradiction"
            prediction = split_frame[f"{method_name}_status"] == POSITIVE_STATUS
            tp = int((truth & prediction).sum())
            fp = int((~truth & prediction).sum())
            fn = int((truth & ~prediction).sum())
            tn = int((~truth & ~prediction).sum())
            auto = split_frame[f"{method_name}_status"].isin(AUTO_STATUSES)
            review = split_frame[f"{method_name}_status"] == "REVIEW"
            not_checked = split_frame[f"{method_name}_status"] == "NOT_CHECKED"
            rows.append(
                {
                    "evaluation_kind": evaluation_kind,
                    "scope_policy": "volume_only_excludes_mass",
                    "split": split_name,
                    "method": method_name,
                    "n": len(split_frame),
                    "TP": tp,
                    "FP": fp,
                    "FN": fn,
                    "TN": tn,
                    **metrics_from_counts(tp, fp, fn, tn),
                    "precision_wilson_95": wilson_interval(tp, tp + fp),
                    "recall_wilson_95": wilson_interval(tp, tp + fn),
                    "automatic_decisions": int(auto.sum()),
                    "automatic_share": float(auto.mean()) if len(auto) else math.nan,
                    "manual_review": int(review.sum()),
                    "manual_review_share": float(review.mean()),
                    "not_checked": int(not_checked.sum()),
                    "not_checked_share": float(not_checked.mean()),
                }
            )
    return pd.DataFrame(rows)


def mass_analysis_table(
    labels: pd.DataFrame, prediction_table: pd.DataFrame
) -> pd.DataFrame:
    """Summarize mass rows separately from the volume metrics."""
    mass_labels = labels.loc[mass_scope_mask(labels)].copy()
    if mass_labels.empty:
        return pd.DataFrame()
    merged = mass_labels.merge(prediction_table, on="sample_id", validate="one_to_one")
    rows: list[dict[str, Any]] = []
    for split_name in ("validation", "test"):
        split_frame = merged.loc[merged["split"] == split_name]
        if split_frame.empty:
            continue
        label_counts = split_frame["gold_label"].value_counts()
        for method_name in METHODS:
            status_counts = split_frame[f"{method_name}_status"].value_counts()
            rows.append(
                {
                    "split": split_name,
                    "method": method_name,
                    "rows": len(split_frame),
                    "consistent": int(label_counts.get("consistent", 0)),
                    "contradiction": int(label_counts.get("contradiction", 0)),
                    "ambiguous": int(label_counts.get("ambiguous", 0)),
                    "insufficient_data": int(label_counts.get("insufficient_data", 0)),
                    "PASS": int(status_counts.get("PASS", 0)),
                    "WARNING": int(status_counts.get("WARNING", 0)),
                    "REVIEW": int(status_counts.get("REVIEW", 0)),
                    "NOT_CHECKED": int(status_counts.get("NOT_CHECKED", 0)),
                }
            )
    return pd.DataFrame(rows)


def quality_from_labels(
    labels: pd.DataFrame, prediction_table: pd.DataFrame
) -> pd.DataFrame:
    """Evaluate only human-confirmed labels separately on validation and test."""
    return _quality_from_subset(
        labels.loc[confirmed_mask(labels)].copy(),
        prediction_table,
        "human_confirmed",
    )


def preliminary_quality_from_labels(
    labels: pd.DataFrame, prediction_table: pd.DataFrame
) -> pd.DataFrame:
    """Evaluate unconfirmed AI-proposed labels as a separate preliminary estimate."""
    preliminary = labels.loc[~confirmed_mask(labels)].copy()
    return _quality_from_subset(
        preliminary, prediction_table, "ai_proposed_unconfirmed"
    )
