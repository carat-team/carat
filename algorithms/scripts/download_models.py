#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["huggingface_hub>=1,<2"]
# ///
"""Downloads the models listed in algorithms/weights/models.json into algorithms/weights/<name>/."""

import hashlib
import json
import logging
import tempfile
import urllib.request
import zipfile
from pathlib import Path

WEIGHTS_DIR = Path(__file__).resolve().parents[1] / "weights"
# Repository files that are not needed to run a model
REPO_ONLY_FILES = ["*.md", ".gitattributes", "*.py", "requirements.txt"]

logger = logging.getLogger("models")


def sha256_of(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download_file(url: str, sha256: str, target: Path) -> None:
    """Fetch one file, unpacking it from a zip archive if needed. An up-to-date file is kept."""
    if target.is_file() and sha256_of(target) == sha256:
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
        downloaded = Path(temporary) / "download"
        urllib.request.urlretrieve(url, downloaded)

        if url.endswith(".zip"):
            with zipfile.ZipFile(downloaded) as archive:
                downloaded = Path(archive.extract(target.name, temporary))

        if sha256_of(downloaded) != sha256:
            raise ValueError(f"Checksum mismatch for {target.name} from {url}")
        downloaded.replace(target)


def download_repository(repo: str, revision: str, directory: Path) -> None:
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import RepositoryNotFoundError

    try:
        snapshot_download(repo, revision=revision, local_dir=directory, ignore_patterns=REPO_ONLY_FILES)
    except RepositoryNotFoundError as error:
        raise SystemExit(
            f"No access to {repo}. The repository is private: join the carat-team organization on Hugging Face, "
            "then run `hf auth login` or set HF_TOKEN."
        ) from error


def main() -> None:
    logging.basicConfig(format="[%(name)s] %(message)s")
    logger.setLevel(logging.INFO)
    models = json.loads((WEIGHTS_DIR / "models.json").read_text(encoding="utf-8"))

    for name, model in models.items():
        if "repo" in model:
            logger.info("%s: %s at %s", name, model["repo"], model["revision"][:8])
            download_repository(model["repo"], model["revision"], WEIGHTS_DIR / name)
            continue

        logger.info("%s: %d file(s)", name, len(model["files"]))
        for filename, source in model["files"].items():
            download_file(source["url"], source["sha256"], WEIGHTS_DIR / name / filename)


if __name__ == "__main__":
    main()
