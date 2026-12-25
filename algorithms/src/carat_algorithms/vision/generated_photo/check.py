from pathlib import Path

from carat_algorithms.core import CheckResult, CheckStatus, ProductCard
from carat_algorithms.vision.generated_photo.detector import GENERATED_PROBABILITY, SepiaDetector, UnsupportedPhotoError


class GeneratedPhotoCheck:
    """The Cogniflex Sepia Image Lite classifier: a second, independent signal next to image_origin."""

    check_id = "generated_photo"
    algorithm_version = 2

    def __init__(self, weights_dir: Path | None = None) -> None:
        self._detector = SepiaDetector(weights_dir) if weights_dir is not None else None

    def run(self, card: ProductCard) -> CheckResult:
        if not card.photos:
            return self._result(CheckStatus.NOT_CHECKED, "NO_PHOTOS", "У карточки нет фото")

        detector = self._detector
        if detector is None or not detector.available:
            return self._result(
                CheckStatus.NOT_CHECKED, "WEIGHTS_MISSING", "Модель проверки фото из Cogniflex не установлена"
            )

        unreadable_photo: int | None = None
        for index, photo in enumerate(card.photos, start=1):
            try:
                probability = detector.probability(photo.content)
            except UnsupportedPhotoError:
                if unreadable_photo is None:
                    unreadable_photo = index
                continue
            if probability >= GENERATED_PROBABILITY:
                return self._result(
                    CheckStatus.WARNING,
                    "SIGNAL",
                    f"Фото {index}: найдены признаки генерации нейросетью, нужна ручная проверка",
                )
        if unreadable_photo is not None:
            return self._result(
                CheckStatus.REVIEW, "UNSUPPORTED_PHOTO", f"Фото {unreadable_photo}: не удалось обработать изображение"
            )
        return self._result(
            CheckStatus.REVIEW, "INCONCLUSIVE", "Признаков генерации не найдено, происхождение фото не установлено"
        )

    def _result(self, status: CheckStatus, reason: str, explanation: str) -> CheckResult:
        return CheckResult(
            check_id=self.check_id,
            status=status,
            reason_code=f"GENERATED_PHOTO_{reason}",
            explanation=explanation,
            field_refs=("photos",),
            algorithm_version=self.algorithm_version,
        )
