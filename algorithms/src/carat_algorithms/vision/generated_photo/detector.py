"""Run the Cogniflex Sepia Image Lite classifier (PE-Core ViT-S/16, timm) on a photo.

Model card: https://huggingface.co/cogniflex/sepia-image-lite. The photo is squashed to the model size without a crop,
normalized and scored; config.json turns the logit into a probability calibrated for an even mix of real and AI.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import torch
    from PIL import Image
    from torch import nn

WEIGHTS_SUBDIRECTORY = "sepia-image-lite"
MODEL_FILE = Path(WEIGHTS_SUBDIRECTORY, "model.safetensors")
CONFIG_FILE = Path(WEIGHTS_SUBDIRECTORY, "config.json")
WEIGHTS_SHA256 = {
    MODEL_FILE: "8bb90cb1f0cd3011813040a6d4a74d8d6cd38c2b2071a034c0f970738d20be6d",
    CONFIG_FILE: "8710428a851eda0a08d861dc34ee4f720c79c1eef4af2e8538322c8300fe2897",
}

MAX_IMAGE_PIXELS = 12_000_000
# 2.5% of real and 70% of AI images on the Cogniflex benchmark (norm view); the card's 0.5 flags 16% of real ones
GENERATED_PROBABILITY = 0.88


class UnsupportedPhotoError(ValueError):
    """The photo cannot be decoded or is too large to decode safely."""


@dataclass(frozen=True)
class ModelConfig:
    architecture: str
    image_size: int
    mean: tuple[float, float, float]
    std: tuple[float, float, float]
    logit_scale: float
    logit_bias: float


def decode(content: bytes) -> Image.Image:
    """Read the size from the header first, so a huge image is never unpacked; apply EXIF orientation."""

    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(content), formats=["JPEG", "PNG", "WEBP"]) as photo:
            if photo.width * photo.height > MAX_IMAGE_PIXELS:
                raise UnsupportedPhotoError("Photo is above the pixel limit")
            return ImageOps.exif_transpose(photo).convert("RGB")
    except UnsupportedPhotoError:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise UnsupportedPhotoError("Photo could not be decoded") from error


def preprocess(image: Image.Image, config: ModelConfig) -> torch.Tensor:
    """The timm transform of the model: bicubic squash to the model size, no crop, mean/std normalization."""

    import numpy as np
    import torch
    from PIL import Image

    size = (config.image_size, config.image_size)
    with image.resize(size, Image.Resampling.BICUBIC) as resized:
        values = np.asarray(resized, dtype=np.float32) / 255.0
    normalized = (values - np.array(config.mean, dtype=np.float32)) / np.array(config.std, dtype=np.float32)
    return torch.as_tensor(np.ascontiguousarray(normalized.transpose(2, 0, 1)))[None]


def calibrated_probability(logit: float, config: ModelConfig) -> float:
    return 1.0 / (1.0 + math.exp(-(logit * config.logit_scale + config.logit_bias)))


class SepiaDetector:
    """Loads the checksum-verified model lazily, once per detector, and runs it behind a lock."""

    def __init__(self, weights_dir: Path) -> None:
        self._directory = weights_dir
        self._lock = threading.Lock()
        self._loaded: tuple[nn.Module, ModelConfig] | None = None

    @property
    def available(self) -> bool:
        return all((self._directory / name).is_file() for name in WEIGHTS_SHA256)

    def probability(self, content: bytes) -> float:
        """Calibrated probability that the photo is AI-generated."""

        import torch

        image = decode(content)
        with self._lock:
            if self._loaded is None:
                self._loaded = self._load()
            model, config = self._loaded
            with torch.inference_mode():
                logit = float(model(preprocess(image, config))[0, 0])
        return calibrated_probability(logit, config)

    def _load(self) -> tuple[nn.Module, ModelConfig]:
        import timm
        from timm.models import load_checkpoint  # pyright: ignore[reportUnknownVariableType]

        for name, digest in WEIGHTS_SHA256.items():
            with (self._directory / name).open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != digest:
                    raise RuntimeError(f"Unexpected SHA-256 of {name}")

        raw = json.loads((self._directory / CONFIG_FILE).read_text(encoding="utf-8"))
        config = ModelConfig(
            architecture=raw["architecture"],
            image_size=raw["image_size"],
            mean=tuple(raw["mean"]),
            std=tuple(raw["std"]),
            logit_scale=raw["logit_scale"],
            logit_bias=raw["logit_bias"],
        )
        model = timm.create_model(config.architecture, pretrained=False, num_classes=1, img_size=config.image_size)
        load_checkpoint(model, str(self._directory / MODEL_FILE), strict=True)
        model.eval()
        return model, config
