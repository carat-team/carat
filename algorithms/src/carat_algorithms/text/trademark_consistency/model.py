"""Portable inference of the ML v3-C trademark detector (task 28)."""

from __future__ import annotations

import base64
import json
import math
import re
import struct
import sys
import unicodedata
from array import array
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Protocol, cast

from carat_algorithms.core import CheckStatus

WEIGHTS_SUBDIRECTORY = "trademark-consistency"
WEIGHTS_FILENAME = "model.json"

ALIASES = {
    "armani": "giorgio armani",
    "byredo parfums": "byredo",
    "d g": "dolce gabbana",
    "dior": "christian dior",
    "francis kurkdjian": "maison francis kurkdjian",
    "hfc": "haute fragrance company",
    "mfk": "maison francis kurkdjian",
    "parfum francis kurkdjian": "maison francis kurkdjian",
    "ysl": "yves saint laurent",
}

NO_BRAND = {
    "n a",
    "nan",
    "no brand",
    "no trademark",
    "none",
    "not specified",
    "без бренда",
    "без знака",
    "без товарного знака",
    "без товарной марки",
    "безтоварного знака",
    "бренд отсутствует",
    "не указан",
    "не указано",
    "нет",
    "нет бренда",
    "отсутствие",
    "отсутствует",
    "товарный знак отсутствует",
}

SUSPECT = {
    "aroma",
    "tester",
    "духи",
    "женская",
    "женские",
    "мужская",
    "мужские",
    "одеколон",
    "парфюм",
    "парфюмерная вода",
    "тестер",
    "туалетная вода",
    "унисекс",
    "честный знак",
}

_GENERIC_TITLES = {
    "парфюмерные средства",
    "парфюмерная продукция",
    "продукция парфюмерная",
    "парфюмерная вода",
    "туалетная вода",
    "духи",
    "одеколон",
    "perfume",
    "fragrance",
    "eau de parfum",
    "eau de toilette",
}
_THRESHOLD_KEYS = (
    "match_threshold",
    "mismatch_threshold",
    "min_evidence",
    "min_margin",
    "unknown_min_evidence",
    "unknown_min_margin",
    "unknown_max_lexical",
)


def normalize(value: str) -> str:
    return re.sub(r"[\W_]+", " ", unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")).strip()


def canonical(value: str) -> str:
    key = normalize(value)
    return ALIASES.get(key, key)


def valid_brand(brand: str) -> bool:
    return bool(
        brand
        and brand not in NO_BRAND
        and brand not in SUSPECT
        and not brand.isdigit()
        and not re.match(r"^(ооо|ао|зао|ип|оао)\b", brand)
    )


def search_normalize(value: str) -> str:
    return "".join(
        "".join(symbol for symbol in unicodedata.normalize("NFD", char) if not unicodedata.combining(symbol))
        if unicodedata.name(char, "").startswith("LATIN")
        else char
        for char in normalize(value)
    )


def mentioned(brand: str, title: str) -> bool:
    canonical_brand = canonical(brand)
    if not canonical_brand:
        return False
    variants = {search_normalize(brand), search_normalize(canonical_brand)}
    variants.update(search_normalize(alias) for alias, target in ALIASES.items() if target == canonical_brand)
    padded = " " + search_normalize(title) + " "
    return any(" " + variant + " " in padded for variant in variants if variant)


def _f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _sigmoid(value: float) -> float:
    if value >= 0:
        return 1 / (1 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1 + exp_value)


@dataclass(frozen=True)
class ModelFinding:
    status: CheckStatus
    reason_code: str
    explanation: str


class TrademarkPredictor(Protocol):
    def predict(self, brand: str, title: str) -> ModelFinding | None: ...


@dataclass(frozen=True)
class _Parameters:
    brands: list[str]
    vocabulary: dict[str, int]
    idf: list[float]
    log_prob: array[float]
    priors: list[float]
    means: list[float]
    scales: list[float]
    coefficients: list[float]
    intercept: float
    thresholds: dict[str, float]

    @classmethod
    def load(cls, path: Path) -> _Parameters:
        data = cast(dict[str, object], json.loads(path.read_text(encoding="utf-8")))
        if data.get("format_version") != 1 or data.get("strategy") != "trademark_v3_c":
            raise ValueError("Unsupported trademark model format")
        brands = cast(list[str], data["brands"])
        vocabulary = cast(dict[str, int], data["vocabulary"])
        idf = cast(list[float], data["idf"])
        priors = cast(list[float], data["priors"])
        means = cast(list[float], data["means"])
        scales = cast(list[float], data["scales"])
        coefficients = cast(list[float], data["coefficients"])
        intercept = cast(float, data["intercept"])
        thresholds = cast(dict[str, float], data["thresholds"])
        log_prob = array("d")
        log_prob.frombytes(base64.b64decode(cast(str, data["log_prob_f64le"]), validate=True))
        if sys.byteorder != "little":
            log_prob.byteswap()
        if (
            len(brands) < 3
            or len(set(brands)) != len(brands)
            or not idf
            or set(vocabulary.values()) != set(range(len(idf)))
            or len(vocabulary) != len(idf)
            or len(log_prob) != len(brands) * len(idf)
            or len(priors) != len(brands)
            or len(means) != 6
            or len(scales) != 6
            or len(coefficients) != 6
            or any(scale <= 0 for scale in scales)
            or set(thresholds) != set(_THRESHOLD_KEYS)
            or not all(
                math.isfinite(value)
                for values in (idf, priors, means, scales, coefficients, [intercept], thresholds.values(), log_prob)
                for value in values
            )
        ):
            raise ValueError("Invalid trademark model parameters")
        return cls(brands, vocabulary, idf, log_prob, priors, means, scales, coefficients, intercept, thresholds)

    def vectorize(self, text: str) -> dict[int, float]:
        # TfidfVectorizer: lowercase, char n-grams 2-5, sublinear TF, float32, L2.
        text = re.sub(r"\s\s+", " ", text.lower())
        counts = Counter(text[start : start + size] for size in range(2, 6) for start in range(len(text) - size + 1))
        values = {
            self.vocabulary[term]: _f32(_f32(1 + _f32(math.log(count))) * self.idf[self.vocabulary[term]])
            for term, count in counts.items()
            if term in self.vocabulary
        }
        norm = math.sqrt(sum(value * value for value in values.values()))
        return {index: _f32(value / norm) for index, value in values.items()} if norm else values

    def features(self, brand: str, title: str) -> tuple[str, float, float, float, float]:
        title_vector = self.vectorize(title)
        brand_vector = self.vectorize(brand)
        feature_count = len(self.idf)
        likelihoods = [
            self.priors[row]
            + sum(self.log_prob[row * feature_count + index] * value for index, value in title_vector.items())
            for row in range(len(self.brands))
        ]
        maximum = max(likelihoods)
        exponentials = [math.exp(value - maximum) for value in likelihoods]
        total = sum(exponentials)
        scores = [value / total for value in exponentials]
        ranked = sorted(range(len(scores)), key=lambda index: -scores[index])
        best, second = ranked[:2]
        own = scores[self.brands.index(brand)] if brand in self.brands else 0.0
        strongest = next(scores[index] for index in ranked if self.brands[index] != brand)
        lexical = sum(_f32(value * brand_vector.get(index, 0.0)) for index, value in title_vector.items())
        features = [
            _f32(value)
            for value in (own, strongest, own - strongest, scores[best], scores[best] - scores[second], lexical)
        ]
        scaled = [
            _f32(_f32(value - _f32(mean)) / _f32(scale))
            for value, mean, scale in zip(features, self.means, self.scales, strict=True)
        ]
        probability = _sigmoid(
            self.intercept + sum(value * coef for value, coef in zip(scaled, self.coefficients, strict=True))
        )
        return self.brands[best], probability, features[3], features[4], features[5]


class PortableTrademarkPredictor:
    """Lazy loading, with no executable serialized objects or training dependencies."""

    def __init__(self, weights_dir: Path | None) -> None:
        self._path = weights_dir / WEIGHTS_SUBDIRECTORY / WEIGHTS_FILENAME if weights_dir is not None else None
        self._lock = Lock()
        self._parameters: _Parameters | None = None

    def _load(self) -> _Parameters | None:
        with self._lock:
            if self._parameters is None and self._path is not None and self._path.is_file():
                self._parameters = _Parameters.load(self._path)
            return self._parameters

    def predict(self, brand: str, title: str) -> ModelFinding | None:
        params = self._load()
        if params is None:
            return None
        return _predict(params, brand, title)


def _predict(params: _Parameters, brand: str, title: str) -> ModelFinding:
    brand_key, text = canonical(brand), normalize(title)
    if not text or len(text) > 500:
        return ModelFinding(CheckStatus.REVIEW, "TRADEMARK_INVALID_INPUT", "Наименование недостаточно информативно")
    missing = not brand_key or brand_key in NO_BRAND or brand_key in {"нет знака", "нет товарного знака", "unbranded"}
    if not missing and not valid_brand(brand_key):
        return ModelFinding(CheckStatus.REVIEW, "TRADEMARK_INVALID_BRAND", "Значение товарного знака неоднозначно")
    if not missing and (text in _GENERIC_TITLES or (len(text.split()) == 1 and brand_key.startswith(text + " "))):
        return ModelFinding(CheckStatus.REVIEW, "TRADEMARK_GENERIC_NAME", "Наименование недостаточно информативно")
    candidate, probability, strength, margin, lexical = params.features(brand_key, text)
    limits = params.thresholds
    direct_conflict = (
        mentioned(candidate, title)
        and not mentioned(brand, title)
        and search_normalize(canonical(candidate)) != search_normalize(brand_key)
    )
    strong = (
        probability <= limits["mismatch_threshold"]
        and strength >= limits["unknown_min_evidence"]
        and margin >= limits["unknown_min_margin"]
        and lexical < limits["unknown_max_lexical"]
    )
    warning = ModelFinding(
        CheckStatus.WARNING,
        "TRADEMARK_MISMATCH",
        f'Заявлен товарный знак "{brand}", модель и наименование указывают на "{candidate}"',
    )
    if missing:
        if direct_conflict and strong and text not in _GENERIC_TITLES and brand_key:
            return warning
        return ModelFinding(CheckStatus.REVIEW, "TRADEMARK_NO_BRAND", "Товарный знак требует отдельной проверки")
    if strength < limits["min_evidence"] or margin < limits["min_margin"]:
        return ModelFinding(
            CheckStatus.REVIEW, "TRADEMARK_LOW_EVIDENCE", "Недостаточно данных для распознавания бренда"
        )
    if brand_key not in params.brands:
        if direct_conflict and strong:
            return warning
        return ModelFinding(CheckStatus.REVIEW, "TRADEMARK_UNKNOWN_BRAND", "Товарный знак неизвестен модели")
    if probability >= limits["match_threshold"]:
        return ModelFinding(
            CheckStatus.PASS,
            "TRADEMARK_MATCH",
            f'Модель прогнозирует соответствие товарного знака "{brand}" наименованию',
        )
    if probability <= limits["mismatch_threshold"] and direct_conflict:
        return warning
    return ModelFinding(
        CheckStatus.REVIEW, "TRADEMARK_UNCERTAIN", "Модель не получила достаточных доказательств соответствия"
    )
