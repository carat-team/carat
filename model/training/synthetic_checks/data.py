"""Local customer-data inventory, connected source groups and temporal audit."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import logging
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, cast

import pandas as pd
from carat_algorithms.core import ProductCard, get_checks
from openpyxl import load_workbook

logger = logging.getLogger(__name__)


FIELD_MAP = {
    "Код товара": "gtin",
    "Дата создания": "created_at",
    "Полное наименование товара": "full_name",
    "Тип парфюмерии": "perfumery_type",
    "Товарный знак": "brand",
    "Заявленный объем": "volume_value",
    "Тип (2716)": "volume_unit",
    "Код ТНВЭД": "tn_ved_code10",
    "Группа ТНВЭД": "tn_ved_code",
}


def normalized(value: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")))


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def group_and_split(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Union both product-code and name identities before any mutation or split."""
    parents = list(range(len(rows)))

    def find(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    seen: dict[tuple[str, str], int] = {}
    for index, row in enumerate(rows):
        identities = [
            ("gtin", str(row.get("gtin", "")).lstrip("0")),
            ("name", normalized(str(row.get("full_name", "")))),
        ]
        for kind, value in identities:
            if not value:
                continue
            previous = seen.setdefault((kind, value), index)
            parents[find(index)] = find(previous)
    components: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for index, row in enumerate(rows):
        components[find(index)].append(row)
    representatives: list[dict[str, Any]] = []
    for members in components.values():
        dated = [row for row in members if row.get("created_at")]
        latest = max(dated or members, key=lambda row: str(row.get("created_at", "")))
        group_id = hashlib.sha256("|".join(sorted(str(row["source_row"]) for row in members)).encode()).hexdigest()[:20]
        for row in members:
            row["source_group"] = group_id
        representatives.append(dict(latest, group_size=len(members)))
    dated_representatives = sorted(
        [row for row in representatives if row.get("created_at")],
        key=lambda row: (row["created_at"], row["source_group"]),
    )
    dates = sorted({row["created_at"] for row in dated_representatives})
    # Keep whole calendar dates together, including ties at quantile boundaries.
    train_date = dated_representatives[max(0, int(len(dated_representatives) * 0.7) - 1)]["created_at"]
    validation_date = dated_representatives[max(0, int(len(dated_representatives) * 0.85) - 1)]["created_at"]
    if len(dates) < 3:
        raise ValueError("Not enough distinct dates for independent chronological splits")
    train_date = min(train_date, dates[-3])
    validation_date = min(max(validation_date, dates[dates.index(train_date) + 1]), dates[-2])
    assignments: dict[str, str] = {}
    for row in representatives:
        date = row.get("created_at", "")
        split = "train" if not date or date <= train_date else "validation" if date <= validation_date else "test"
        row["split"] = split
        assignments[row["source_group"]] = split
    for row in rows:
        row["split"] = assignments[row["source_group"]]
    return representatives


def load_catalog(path: Path) -> list[dict[str, Any]]:
    frame: Any = cast(Any, pd).read_excel(path, dtype=str, keep_default_na=False)
    rename: dict[str, str] = {}
    for column in frame.columns:
        clean = re.sub(r"\s*\(\d+\)", "", column).strip()
        if column == "Тип (2716)":
            rename[column] = "volume_unit"
        elif clean in FIELD_MAP:
            rename[column] = FIELD_MAP[clean]
    frame = frame.rename(columns=rename)
    required = {"gtin", "created_at", "full_name", "brand", "perfumery_type", "volume_value", "volume_unit"}
    if not required <= set(frame.columns):
        raise ValueError(f"Catalog fields missing: {sorted(required - set(frame.columns))}")
    frame["created_at"] = (
        cast(Any, pd).to_datetime(frame["created_at"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")
    )
    rows = frame[[column for column in frame.columns if column in set(FIELD_MAP.values())]].to_dict(orient="records")
    return [dict(row, source_row=index + 2) for index, row in enumerate(rows)]


def to_card(row: dict[str, Any]) -> ProductCard:
    value = str(row.get("volume_value", "")).replace(",", ".").strip()
    volume = None
    if value:
        try:
            volume = {"value": float(value), "unit": row.get("volume_unit", "")}
        except ValueError:
            pass  # Raw invalid values remain recorded in the source audit.
    return ProductCard.model_validate(
        {
            "gtin": row.get("gtin") or None,
            "full_name": row.get("full_name") or None,
            "brand": row.get("brand") or None,
            "perfumery_type": row.get("perfumery_type") or None,
            "tn_ved_code10": row.get("tn_ved_code10") or None,
            "tn_ved_code": row.get("tn_ved_code") or None,
            "volume": volume,
        }
    )


def prepare(data_dir: Path, artifacts: Path, results: Path) -> list[dict[str, Any]]:
    catalogs = sorted(data_dir.glob("ТГ Парфюмерия*все атрибуты*.xlsx"))
    if not catalogs:
        raise FileNotFoundError("Customer attribute catalog was not supplied")
    if len(catalogs) > 1:
        raise ValueError("Use a data directory with exactly one attribute catalog to avoid silent source selection")
    rows = load_catalog(catalogs[0])
    representatives = group_and_split(rows)
    artifacts.mkdir(parents=True, exist_ok=True)
    with gzip.open(artifacts / "catalog.jsonl.gz", "wt", encoding="utf-8") as target:
        for row in rows:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
    with gzip.open(artifacts / "source_groups.jsonl.gz", "wt", encoding="utf-8") as target:
        for row in representatives:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
    manifest = [
        {"file": path.name, "bytes": path.stat().st_size, "sha256": digest(path)}
        for path in sorted(data_dir.iterdir())
        if path.is_file() and path.name != "Духи (фото).xlsx"
    ]
    split_summary: dict[str, Any] = {}
    for split in ("train", "validation", "test"):
        part = [row for row in representatives if row["split"] == split]
        dates = [row["created_at"] for row in part if row["created_at"]]
        split_summary[split] = {
            "groups": len(part),
            "min_date": min(dates) if dates else None,
            "max_date": max(dates) if dates else None,
        }
    if not all(split_summary[split]["groups"] for split in split_summary):
        raise ValueError("An empty split cannot be used for training or validation")
    audit: dict[str, Any] = {
        "sources": manifest,
        "rows": len(rows),
        "groups": len(representatives),
        "splits": split_summary,
        "missing_dates": sum(not row["created_at"] for row in rows),
        "type_counts": dict(Counter(row["perfumery_type"] for row in rows)),
        "split_policy": (
            "Connected components by normalized name or GTIN; latest representative, "
            "whole-date chronological 70/15/15 cutoffs; undated groups train only"
        ),
        "limits": (
            "Attribute values and recency are not ground-truth quality labels; "
            "source dates describe creation, not last correction."
        ),
    }
    schema_path = data_dir / "Attributes Model.xlsx"
    schema: dict[str, int] = {}
    named_types: dict[str, str] = {}
    if schema_path.is_file():
        workbook = load_workbook(schema_path, read_only=True, data_only=True)
        for cells in workbook.worksheets[0].iter_rows(min_row=2, values_only=True):
            if isinstance(cells[4], str) and isinstance(cells[8], (int, float)):
                schema[cells[4].strip()] = int(cells[8])
        for cells in workbook["Парфюмерия_справочники"].iter_rows(values_only=True):
            code, description = str(cells[0] or ""), str(cells[1] or "")
            if re.fullmatch(r"[0-9]{10}", code) and description.startswith(code + " "):
                named_types[description[len(code) :].strip().upper()] = code
        workbook.close()
    write_json(artifacts / "field_lengths.json", schema)
    write_json(artifacts / "tnved_named_types.json", named_types)
    csv_path = data_dir / "perfumery_brands.csv"
    if csv_path.is_file():
        counts: Counter[str] = Counter()
        with csv_path.open(encoding="utf-8-sig", newline="") as source:
            for record in csv.DictReader(source):
                counts["parsed_rows"] += 1
                counts["multiline_text"] += bool(re.search(r"[\r\n]", record.get("text", "")))
                counts["empty_text"] += not bool(record.get("text", "").strip())
                counts["empty_brand"] += not bool(record.get("brand", "").strip())
        audit["brands_csv"] = {
            **counts,
            "used_for_training": False,
            "reason": "No dates; excluded from temporal training to prevent catalog overlap and invented timestamps",
        }
    write_json(results / "source_audit.json", audit)
    checks = {check.check_id: check for check in get_checks()}
    text_checks = {
        key: checks[key]
        for key in ("gtin_format", "brand_value", "volume_vs_name", "perfumery_type", "name_composition")
        if key in checks
    }
    yearly: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    for index, row in enumerate(rows):
        year = row["created_at"][:4] or "undated"
        card = to_card(row)
        for check_id, check in text_checks.items():
            finding = check.run(card)
            yearly[year][check_id][finding.status.value] += 1
        if index and index % 20_000 == 0:
            logger.info("Audited %d/%d source cards", index, len(rows))
    report: dict[str, Any] = {}
    for year, checked in sorted(yearly.items()):
        report[year] = {}
        for check_id, statuses in checked.items():
            decided = statuses["PASS"] + statuses["WARNING"]
            total = sum(statuses.values())
            report[year][check_id] = {
                "statuses": dict(statuses),
                "cards": total,
                "warning_rate_all": statuses["WARNING"] / total,
                "warning_rate_decided": statuses["WARNING"] / decided if decided else None,
                "decided_coverage": decided / total,
            }
    write_json(
        results / "temporal_audit.json",
        {
            "by_creation_year": report,
            "interpretation": (
                "Warning frequencies, not verified error rates. Compare coverage and population shifts; "
                "do not infer cleanliness from date. Default brand config and ML weights are absent in this audit."
            ),
        },
    )
    return representatives
