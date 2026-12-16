"""Check adapter for Carat task 28."""

from pathlib import Path

from carat_algorithms.core import CheckResult, CheckStatus, ProductCard
from carat_algorithms.text.trademark_consistency.model import PortableTrademarkPredictor, TrademarkPredictor


class TrademarkConsistencyCheck:
    check_id = "trademark_consistency"
    algorithm_version = 1

    def __init__(self, weights_dir: Path | None = None, *, predictor: TrademarkPredictor | None = None) -> None:
        self._predictor = predictor if predictor is not None else PortableTrademarkPredictor(weights_dir)

    def run(self, card: ProductCard) -> CheckResult:
        if card.brand is None or card.full_name is None:
            return self._result(CheckStatus.NOT_CHECKED, "TRADEMARK_MISSING_INPUT", "Не указаны бренд или наименование")
        if not card.brand.strip() or not card.full_name.strip():
            return self._result(CheckStatus.REVIEW, "TRADEMARK_EMPTY_INPUT", "Бренд или наименование пустые")
        finding = self._predictor.predict(card.brand, card.full_name)
        if finding is None:
            return self._result(
                CheckStatus.NOT_CHECKED, "TRADEMARK_WEIGHTS_MISSING", "Модель товарных знаков не установлена"
            )
        return self._result(finding.status, finding.reason_code, finding.explanation)

    def _result(self, status: CheckStatus, reason_code: str, explanation: str) -> CheckResult:
        return CheckResult(
            check_id=self.check_id,
            status=status,
            reason_code=reason_code,
            explanation=explanation,
            field_refs=("brand", "fullName"),
            algorithm_version=self.algorithm_version,
        )
