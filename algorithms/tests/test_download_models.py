import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

ALGORITHMS_DIR = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location("download_models", ALGORITHMS_DIR / "scripts/download_models.py")
assert spec is not None and spec.loader is not None
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def test_download_file_unpacks_and_verifies(tmp_path: Path) -> None:
    archive = tmp_path / "model.zip"
    with zipfile.ZipFile(archive, "w") as file:
        file.writestr("model.bin", b"weights")
    target = tmp_path / "weights" / "model.bin"

    with pytest.raises(ValueError, match="Checksum mismatch"):
        script.download_file(archive.as_uri(), "0" * 64, target)
    assert not target.exists()

    script.download_file(archive.as_uri(), hashlib.sha256(b"weights").hexdigest(), target)
    assert target.read_bytes() == b"weights"
    assert list(target.parent.iterdir()) == [target]


def test_manifest_covers_model_directories() -> None:
    manifest = json.loads((ALGORITHMS_DIR / "weights/models.json").read_text(encoding="utf-8"))

    assert {"easyocr", "isnet", "trademark-consistency", "image-origin"} <= manifest.keys()
