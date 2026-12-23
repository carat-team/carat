import io
import json
from pathlib import Path

import pytest
from PIL import Image

from carat_algorithms.core import CardPhoto, CheckStatus, ProductCard, get_checks
from carat_algorithms.vision.generated_photo import GeneratedPhotoCheck
from carat_algorithms.vision.generated_photo.detector import (
    FACE_DETECTOR_SUBDIRECTORY,
    FACE_DETECTOR_WEIGHTS,
    INPUT_SIZE,
    WEIGHTS_SHA256,
    WEIGHTS_SUBDIRECTORY,
    Prediction,
    ResnetDetector,
    UnsupportedPhotoError,
    decode,
    preprocess,
)


def _photo(fmt: str = "PNG", size: tuple[int, int] = (300, 200)) -> CardPhoto:
    stream = io.BytesIO()
    with Image.new("RGB", size, (95, 155, 210)) as image:
        image.save(stream, format=fmt)
    return CardPhoto(content=stream.getvalue())


MANIFEST = Path(__file__).resolve().parents[3] / "weights" / "models.json"


@pytest.fixture
def weights_dir(tmp_path: Path) -> Path:
    for relative in WEIGHTS_SHA256:
        (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / relative).write_bytes(b"not the real weights")
    return tmp_path


def _fake_predict(monkeypatch: pytest.MonkeyPatch, predictions: list[Prediction | None]) -> None:
    queue = iter(predictions)

    def predict(_detector: ResnetDetector, _content: bytes) -> Prediction:
        prediction = next(queue)
        if prediction is None:
            raise UnsupportedPhotoError("broken")
        return prediction

    monkeypatch.setattr(ResnetDetector, "predict", predict)


def test_registered_check_with_no_photos() -> None:
    check = next(check for check in get_checks() if check.check_id == "generated_photo")
    assert check.run(ProductCard()).reason_code == "GENERATED_PHOTO_NO_PHOTOS"


@pytest.mark.parametrize("with_directory", [True, False], ids=["empty_directory", "no_weights_dir"])
def test_missing_weights(tmp_path: Path, with_directory: bool) -> None:
    check = GeneratedPhotoCheck(tmp_path if with_directory else None)
    result = check.run(ProductCard(photos=(_photo(),)))
    assert (result.status, result.reason_code) == (CheckStatus.NOT_CHECKED, "GENERATED_PHOTO_WEIGHTS_MISSING")


def test_one_missing_file_counts_as_missing_weights(weights_dir: Path) -> None:
    (weights_dir / next(iter(WEIGHTS_SHA256))).unlink()
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(),)))
    assert result.reason_code == "GENERATED_PHOTO_WEIGHTS_MISSING"


def test_signal_names_the_photo_and_the_model(weights_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_predict(
        monkeypatch, [Prediction(generated=False, face_model=False), Prediction(generated=True, face_model=True)]
    )
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(), _photo())))
    assert (result.status, result.reason_code) == (CheckStatus.WARNING, "GENERATED_PHOTO_SIGNAL")
    assert result.explanation.startswith("Фото 2: модель для фото с лицами")
    assert result.field_refs == ("photos",)


def test_signal_after_an_unreadable_photo(weights_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_predict(monkeypatch, [None, Prediction(generated=True, face_model=False)])
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(), _photo())))
    assert result.reason_code == "GENERATED_PHOTO_SIGNAL"
    assert "общая модель" in result.explanation


def test_unreadable_photo_without_signal(weights_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_predict(monkeypatch, [Prediction(generated=False, face_model=False), None])
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(), _photo())))
    assert (result.status, result.reason_code) == (CheckStatus.REVIEW, "GENERATED_PHOTO_UNSUPPORTED_PHOTO")
    assert result.explanation.startswith("Фото 2")


def test_no_signal_is_inconclusive(weights_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_predict(monkeypatch, [Prediction(generated=False, face_model=False)])
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(),)))
    assert (result.status, result.reason_code) == (CheckStatus.REVIEW, "GENERATED_PHOTO_INCONCLUSIVE")


def test_unexpected_weights_are_refused(weights_dir: Path) -> None:
    with pytest.raises(RuntimeError, match="SHA-256"):
        ResnetDetector(weights_dir).predict(_photo().content)


@pytest.mark.parametrize("content", [b"", b"not an image"], ids=["empty", "garbage"])
def test_undecodable_photo(content: bytes) -> None:
    with pytest.raises(UnsupportedPhotoError):
        decode(content)


def test_photo_above_the_pixel_limit_is_not_decoded() -> None:
    with pytest.raises(UnsupportedPhotoError, match="pixel limit"):
        decode(_photo(size=(4000, 3001)).content)


def test_manifest_lists_the_weights() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest[WEIGHTS_SUBDIRECTORY]["repo"] == "cogniflex/image-detector"
    face_detector = manifest[FACE_DETECTOR_SUBDIRECTORY]["files"][FACE_DETECTOR_WEIGHTS.name]
    assert face_detector["sha256"] == WEIGHTS_SHA256[FACE_DETECTOR_WEIGHTS]


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_model_input(fmt: str) -> None:
    tensor = preprocess(decode(_photo(fmt).content))
    assert tuple(tensor.shape) == (1, 3, INPUT_SIZE, INPUT_SIZE)
    # Lossy JPEG and WebP move a flat color by a few levels
    assert abs(float(tensor[0, 0, 0, 0]) - (95 / 255 - 0.485) / 0.229) < 0.05
    assert abs(float(tensor[0, 2, 0, 0]) - (210 / 255 - 0.406) / 0.225) < 0.05
