"""Features read observable card text fields only, never labels or generator metadata."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from data import normalized
from synthesis import ALIASES, TYPES


def visible_text(sample: dict[str, Any]) -> str:
    attributes = sample["attributes"]
    return " ".join(
        f"{field}={attributes.get(field, '')}"
        for field in ("fullName", "brand", "perfumeryType", "gtin", "tnVedCode10", "volume")
    )


def _digits_features(value: str) -> dict[str, float]:
    digits = [int(char) if char in "0123456789" else -1 for char in value]
    total = sum(digit * (3 if index % 2 == 0 else 1) for index, digit in enumerate(digits[-2::-1])) if digits else 0
    result = {
        "code_length": float(len(value)),
        "code_ascii_digits": float(bool(value) and all(0 <= item for item in digits)),
        "code_weighted_sum": float(total),
        "code_last": float(digits[-1] if digits else -1),
    }
    result.update({f"code_digit_{index}": float(digits[index] if index < len(digits) else -1) for index in range(16)})
    return result


def numeric_features(sample: dict[str, Any], artifacts: Path) -> dict[str, float]:
    attributes = sample["attributes"]
    name = str(attributes.get("fullName") or "")
    brand = str(attributes.get("brand") or "")
    declared = str(attributes.get("perfumeryType") or "")
    name_norm, brand_norm = normalized(name), normalized(brand)
    words = name_norm.split()
    result: dict[str, float] = {}
    for field in ("fullName", "brand", "perfumeryType", "gtin", "tnVedCode10", "tnVedCode"):
        value = str(attributes.get(field) or "")
        result[f"{field}_chars"] = float(len(value))
        result[f"{field}_tokens"] = float(len(value.split()))
        result[f"{field}_digits"] = float(sum(char.isdigit() for char in value))
    countries: list[Any] = attributes.get("country") or []
    result["country_max_chars"] = float(max((len(str(value)) for value in countries), default=0))
    result["brand_in_name"] = float(bool(brand_norm) and brand_norm in name_norm)
    result["brand_token_overlap"] = len(set(brand_norm.split()) & set(words)) / max(1, len(set(brand_norm.split())))
    result["brand_nearest_similarity"] = max(
        (SequenceMatcher(None, brand_norm, word).ratio() for word in words), default=0.0
    )
    name_fixed = name_norm.translate(str.maketrans({"o": "о", "a": "а", "u": "и"}))
    for index, (canonical, aliases) in enumerate(zip(TYPES, ALIASES, strict=True)):
        declared_match = float(normalized(canonical) == normalized(declared))
        matched = float(any(normalized(alias) in name_norm or normalized(alias) in name_fixed for alias in aliases))
        result[f"declared_type_{index}"] = declared_match
        result[f"name_type_{index}"] = matched
        result[f"type_interaction_{index}"] = declared_match * matched
    amounts = re.findall(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(мл|ml|л|l)\b", name, flags=re.IGNORECASE)
    normalized_amounts = [
        float(value.replace(",", ".")) * (1000 if unit.lower() in ("л", "l") else 1) for value, unit in amounts
    ]
    volume: dict[str, Any] = attributes.get("volume") or {}
    declared_volume = float(volume.get("value", 0))
    if str(volume.get("unit", "")).lower() in ("л", "l"):
        declared_volume *= 1000
    result["amount_count"] = float(len(amounts))
    result["declared_volume"] = math.log1p(max(0, declared_volume))
    result["name_volume"] = math.log1p(max(0, normalized_amounts[0])) if normalized_amounts else -1.0
    result["volume_ratio"] = declared_volume / max(1e-6, normalized_amounts[0]) if normalized_amounts else -1.0
    code = str(attributes.get("gtin") or "")
    result.update(_digits_features(code))
    tnv = str(attributes.get("tnVedCode10") or "")
    for position in range(10):
        result[f"tnv_digit_{position}"] = float(
            int(tnv[position]) if position < len(tnv) and tnv[position].isascii() and tnv[position].isdigit() else -1
        )
    result["tnv_numeric"] = float(int(tnv) if tnv.isascii() and tnv.isdigit() else -1)
    if not all(math.isfinite(value) for value in result.values()):
        raise ValueError("Features must be finite")
    return result


def feature_rows(samples: Sequence[dict[str, Any]], artifacts: Path) -> list[dict[str, float]]:
    return [numeric_features(sample, artifacts) for sample in samples]
