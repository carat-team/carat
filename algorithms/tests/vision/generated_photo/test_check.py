import io
import json
from pathlib import Path

import pytest
from PIL import Image

from carat_algorithms.core import CardPhoto, CheckStatus, ProductCard, get_checks
from carat_algorithms.vision.generated_photo import GeneratedPhotoCheck
from carat_algorithms.vision.generated_photo.detector import (
    GENERATED_PROBABILITY,
    WEIGHTS_SHA256,
    WEIGHTS_SUBDIRECTORY,
    ModelConfig,
    SepiaDetector,
    UnsupportedPhotoError,
    calibrated_probability,
    decode,
    preprocess,
)

MANIFEST = Path(__file__).resolve().parents[3] / "weights" / "models.json"
CONFIG = ModelConfig(
    architecture="vit_pe_core_small_patch16_384",
    image_size=224,
    mean=(0.5, 0.5, 0.5),
    std=(0.5, 0.5, 0.5),
    logit_scale=0.6796944638315531,
    logit_bias=-0.4629996577758018,
)


def _photo(fmt: str = "PNG", size: tuple[int, int] = (300, 200)) -> CardPhoto:
    stream = io.BytesIO()
    with Image.new("RGB", size, (95, 155, 210)) as image:
        image.save(stream, format=fmt)
    return CardPhoto(content=stream.getvalue())


@pytest.fixture
def weights_dir(tmp_path: Path) -> Path:
    for relative in WEIGHTS_SHA256:
        (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / relative).write_bytes(b"not the real weights")
    return tmp_path


def _fake_probability(monkeypatch: pytest.MonkeyPatch, probabilities: list[float | None]) -> None:
    queue = iter(probabilities)

    def probability(_detector: SepiaDetector, _content: bytes) -> float:
        value = next(queue)
        if value is None:
            raise UnsupportedPhotoError("broken")
        return value

    monkeypatch.setattr(SepiaDetector, "probability", probability)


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


def test_signal_names_the_photo(weights_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_probability(monkeypatch, [GENERATED_PROBABILITY - 0.01, GENERATED_PROBABILITY])
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(), _photo())))
    assert (result.status, result.reason_code) == (CheckStatus.WARNING, "GENERATED_PHOTO_SIGNAL")
    assert result.explanation.startswith("Фото 2:")
    assert result.field_refs == ("photos",)


def test_signal_after_an_unreadable_photo(weights_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_probability(monkeypatch, [None, 0.99])
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(), _photo())))
    assert result.reason_code == "GENERATED_PHOTO_SIGNAL"


def test_unreadable_photo_without_signal(weights_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_probability(monkeypatch, [0.1, None])
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(), _photo())))
    assert (result.status, result.reason_code) == (CheckStatus.REVIEW, "GENERATED_PHOTO_UNSUPPORTED_PHOTO")
    assert result.explanation.startswith("Фото 2")


def test_calibrated_half_is_not_a_signal(weights_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_probability(monkeypatch, [0.5])
    result = GeneratedPhotoCheck(weights_dir).run(ProductCard(photos=(_photo(),)))
    assert (result.status, result.reason_code) == (CheckStatus.REVIEW, "GENERATED_PHOTO_INCONCLUSIVE")


def test_unexpected_weights_are_refused(weights_dir: Path) -> None:
    with pytest.raises(RuntimeError, match="SHA-256"):
        SepiaDetector(weights_dir).probability(_photo().content)


@pytest.mark.parametrize("content", [b"", b"not an image"], ids=["empty", "garbage"])
def test_undecodable_photo(content: bytes) -> None:
    with pytest.raises(UnsupportedPhotoError):
        decode(content)


def test_photo_above_the_pixel_limit_is_not_decoded() -> None:
    with pytest.raises(UnsupportedPhotoError, match="pixel limit"):
        decode(_photo(size=(4000, 3001)).content)


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_model_input(fmt: str) -> None:
    tensor = preprocess(decode(_photo(fmt).content), CONFIG)
    assert tuple(tensor.shape) == (1, 3, 224, 224)
    # Lossy JPEG and WebP move a flat color by a few levels
    assert abs(float(tensor[0, 0, 0, 0]) - (95 / 255 - 0.5) / 0.5) < 0.05
    assert abs(float(tensor[0, 2, 0, 0]) - (210 / 255 - 0.5) / 0.5) < 0.05


def test_calibration() -> None:
    assert calibrated_probability(-CONFIG.logit_bias / CONFIG.logit_scale, CONFIG) == pytest.approx(0.5)
    assert calibrated_probability(10.0, CONFIG) > calibrated_probability(0.0, CONFIG)


def test_manifest_pins_the_model() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest[WEIGHTS_SUBDIRECTORY] == {
        "repo": "cogniflex/sepia-image-lite",
        "revision": "ce4e40dffc1b7733d3291c78287d887b01dc8252",
    }
