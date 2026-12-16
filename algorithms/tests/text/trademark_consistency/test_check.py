import base64
import json
import struct
from pathlib import Path

import pytest

from carat_algorithms.core import CheckStatus, ProductCard
from carat_algorithms.text.trademark_consistency import TrademarkConsistencyCheck
from carat_algorithms.text.trademark_consistency.model import ModelFinding, canonical, mentioned, normalize


class FakePredictor:
    def __init__(self, status: CheckStatus) -> None:
        self.status = status
        self.calls = 0

    def predict(self, brand: str, title: str) -> ModelFinding:
        self.calls += 1
        return ModelFinding(self.status, "TRADEMARK_TEST", "Тестовое решение модели")


@pytest.mark.parametrize("status", [CheckStatus.PASS, CheckStatus.WARNING, CheckStatus.REVIEW])
def test_model_result(status: CheckStatus) -> None:
    predictor = FakePredictor(status)
    check = TrademarkConsistencyCheck(predictor=predictor)
    result = check.run(ProductCard(brand="Chanel", full_name="Gucci Bloom"))
    assert result.status == status
    assert result.check_id == "trademark_consistency"
    assert result.algorithm_version == 1
    assert result.field_refs == ("brand", "fullName")
    assert result.reason_code == "TRADEMARK_TEST"
    assert predictor.calls == 1


@pytest.mark.parametrize("card", [ProductCard(), ProductCard(brand="Chanel"), ProductCard(full_name="Name")])
def test_missing_fields(card: ProductCard) -> None:
    predictor = FakePredictor(CheckStatus.PASS)
    result = TrademarkConsistencyCheck(predictor=predictor).run(card)
    assert result.status == CheckStatus.NOT_CHECKED
    assert predictor.calls == 0


@pytest.mark.parametrize("card", [ProductCard(brand="", full_name="Name"), ProductCard(brand="Brand", full_name=" ")])
def test_empty_fields(card: ProductCard) -> None:
    assert TrademarkConsistencyCheck().run(card).status == CheckStatus.REVIEW


def test_missing_weights(tmp_path: Path) -> None:
    result = TrademarkConsistencyCheck(tmp_path).run(ProductCard(brand="Chanel", full_name="Chanel No 5"))
    assert result.status == CheckStatus.NOT_CHECKED
    assert result.reason_code == "TRADEMARK_WEIGHTS_MISSING"


def test_normalization() -> None:
    assert normalize("  PARFUM\u2014É  ") == "parfum é"
    assert canonical("Dior") == "christian dior"
    assert mentioned("Lancôme", "LANCOME La Vie Est Belle")
    assert not mentioned("Dior", "Diorama")


@pytest.fixture
def portable_weights(tmp_path: Path) -> Path:
    # Tiny deterministic model, not the trained production artifact.
    folder = tmp_path / "trademark_consistency"
    folder.mkdir()
    log_prob = [0.0, -15.0, -15.0, -15.0, 0.0, -15.0, -15.0, -15.0, 0.0]
    data = {
        "format_version": 1,
        "strategy": "trademark_v3_c",
        "brands": ["chanel", "gucci", "byredo"],
        "vocabulary": {"ch": 0, "gu": 1, "by": 2},
        "idf": [1.0, 1.0, 1.0],
        "log_prob_f64le": base64.b64encode(struct.pack("<9d", *log_prob)).decode("ascii"),
        "priors": [0.0, 0.0, 0.0],
        "means": [0.0] * 6,
        "scales": [1.0] * 6,
        "coefficients": [12.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "intercept": -6.0,
        "thresholds": {
            "match_threshold": 0.8,
            "mismatch_threshold": 0.2,
            "min_evidence": 0.25,
            "min_margin": 0.1,
            "unknown_min_evidence": 0.65,
            "unknown_min_margin": 0.35,
            "unknown_max_lexical": 0.25,
        },
    }
    (folder / "model.json").write_text(json.dumps(data), encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("brand", "title", "expected"),
    [
        ("Chanel", "Chanel Allure", CheckStatus.PASS),
        ("Chanel", "Gucci Bloom", CheckStatus.WARNING),
        ("Chanel", "GU fragrance", CheckStatus.REVIEW),
        ("Без товарного знака", "Gucci Bloom", CheckStatus.WARNING),
        ("Chanel", "Парфюмерная вода", CheckStatus.REVIEW),
    ],
)
def test_portable_model(brand: str, title: str, expected: CheckStatus, portable_weights: Path) -> None:
    result = TrademarkConsistencyCheck(portable_weights).run(ProductCard(brand=brand, full_name=title))
    assert result.status == expected


def test_model_loads_once(portable_weights: Path) -> None:
    check = TrademarkConsistencyCheck(portable_weights)
    card = ProductCard(brand="Chanel", full_name="Gucci Bloom")
    assert check.run(card).status == CheckStatus.WARNING
    (portable_weights / "trademark_consistency" / "model.json").unlink()
    assert check.run(card).status == CheckStatus.WARNING
