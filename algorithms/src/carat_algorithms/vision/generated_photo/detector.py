"""Run the Cogniflex photo classifiers: two ResNet18 models, one for photos with faces and one for the rest.

Ported from Cogniflex inference/app/detectors/photo_detector.py. Cogniflex picked the model with an OpenCV Haar
cascade; OpenCV 5 no longer ships CascadeClassifier, so faces are found with YuNet (cv2.FaceDetectorYN) instead.
"""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    import cv2
    import torch
    from cv2.typing import MatLike
    from torch import nn

WEIGHTS_SUBDIRECTORY = "image-detector"
FACE_DETECTOR_SUBDIRECTORY = "yunet"
GENERAL_WEIGHTS = Path(WEIGHTS_SUBDIRECTORY, "general.pth")
FACES_WEIGHTS = Path(WEIGHTS_SUBDIRECTORY, "faces.pth")
FACE_DETECTOR_WEIGHTS = Path(FACE_DETECTOR_SUBDIRECTORY, "face_detection_yunet_2023mar.onnx")
WEIGHTS_SHA256 = {
    GENERAL_WEIGHTS: "2aebf19ae7b06406e8ebfb330716337021e7965d91530627688ca41ffac63ab1",
    FACES_WEIGHTS: "6be1020d23a3cedbdfcfac7baded565847d315fbef539eb26a2406a6827b977a",
    FACE_DETECTOR_WEIGHTS: "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
}

MAX_IMAGE_PIXELS = 12_000_000
INPUT_SIZE = 224
RESNET18_FEATURES = 512
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
GENERATED_CLASS = 1
GENERATED_PROBABILITY = 0.5
FACE_SCORE_THRESHOLD = 0.9
FACE_NMS_THRESHOLD = 0.3
FACE_DETECTION_MAX_SIDE = 640


class UnsupportedPhotoError(ValueError):
    """The photo cannot be decoded or is too large to decode safely."""


@dataclass(frozen=True)
class Prediction:
    generated: bool
    face_model: bool


def decode(content: bytes) -> MatLike:
    """Decode to BGR like Cogniflex did, after reading the size from the header so a huge image is never unpacked."""

    import io

    import cv2
    import numpy as np
    from PIL import Image

    try:
        with Image.open(io.BytesIO(content), formats=["JPEG", "PNG", "WEBP"]) as photo:
            width, height = photo.size
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise UnsupportedPhotoError("Photo could not be decoded") from error
    if width * height > MAX_IMAGE_PIXELS:
        raise UnsupportedPhotoError("Photo is above the pixel limit")

    image = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise UnsupportedPhotoError("Photo could not be decoded")
    return image


def preprocess(image_bgr: MatLike) -> torch.Tensor:
    """Same input as the Cogniflex training transform: RGB resized to 224x224, ImageNet normalization."""

    import cv2
    import numpy as np
    import torch
    from PIL import Image

    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    with Image.fromarray(rgb).resize((INPUT_SIZE, INPUT_SIZE), Image.Resampling.BILINEAR) as resized:
        values = np.asarray(resized, dtype=np.float32) / 255.0
    normalized = (values - np.array(MEAN, dtype=np.float32)) / np.array(STD, dtype=np.float32)
    return torch.as_tensor(np.ascontiguousarray(normalized.transpose(2, 0, 1)))[None]


class ResnetDetector:
    """Loads the three checksum-verified models lazily, once per detector, and runs them behind one lock."""

    def __init__(self, weights_dir: Path) -> None:
        self._directory = weights_dir
        self._lock = threading.Lock()
        self._models: tuple[nn.Module, nn.Module, cv2.FaceDetectorYN] | None = None

    @property
    def available(self) -> bool:
        return all((self._directory / name).is_file() for name in WEIGHTS_SHA256)

    def predict(self, content: bytes) -> Prediction:
        import torch

        image = decode(content)
        with self._lock:
            if self._models is None:
                self._models = self._load()
            general, faces, face_detector = self._models
            face_model = _has_face(face_detector, image)
            with torch.no_grad():
                logits = (faces if face_model else general)(preprocess(image))
            probability = float(torch.softmax(logits, dim=1)[0, GENERATED_CLASS])
        return Prediction(generated=probability > GENERATED_PROBABILITY, face_model=face_model)

    def _load(self) -> tuple[nn.Module, nn.Module, cv2.FaceDetectorYN]:
        import cv2

        for name, digest in WEIGHTS_SHA256.items():
            with (self._directory / name).open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != digest:
                    raise RuntimeError(f"Unexpected SHA-256 of {name}")

        face_detector = cv2.FaceDetectorYN.create(
            str(self._directory / FACE_DETECTOR_WEIGHTS),
            "",
            (FACE_DETECTION_MAX_SIDE, FACE_DETECTION_MAX_SIDE),
            FACE_SCORE_THRESHOLD,
            FACE_NMS_THRESHOLD,
        )
        return self._resnet(GENERAL_WEIGHTS), self._resnet(FACES_WEIGHTS), face_detector

    def _resnet(self, name: Path) -> nn.Module:
        import torch
        from torch import nn
        from torchvision import models  # pyright: ignore[reportMissingTypeStubs]

        model = cast("nn.Module", models.resnet18(weights=None))  # pyright: ignore[reportUnknownMemberType]
        model.fc = nn.Linear(RESNET18_FEATURES, 2)
        model.load_state_dict(torch.load(self._directory / name, map_location="cpu", weights_only=True))
        model.eval()
        return model


def _has_face(face_detector: cv2.FaceDetectorYN, image_bgr: MatLike) -> bool:
    import cv2

    height, width = image_bgr.shape[:2]
    scale = min(1.0, FACE_DETECTION_MAX_SIDE / max(height, width))
    if scale < 1.0:
        width, height = max(1, round(width * scale)), max(1, round(height * scale))
        image_bgr = cv2.resize(image_bgr, (width, height), interpolation=cv2.INTER_AREA)
    face_detector.setInputSize((width, height))
    # The stubs say a Mat, but detect() returns None when there are no faces
    faces = cast("MatLike | None", face_detector.detect(image_bgr)[1])
    return faces is not None and len(faces) > 0
