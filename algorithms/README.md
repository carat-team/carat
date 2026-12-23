# Algorithms

The library of product-card checks behind Carat. You give it a product card (attributes and photos), and each
check returns one result: a status, a reason code and a sentence in Russian that explains the verdict.

The library does not accept or reject cards. It reports what it found, and the consumer (the Carat frontend or
the Честный Знак services) applies its own policy.

It has no web server, no database and no network access. The backend imports it as a regular Python package,
and you can run and test every check without starting anything else.

## Setup

You need [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/). uv installs Python 3.12 for you.

```sh
cd algorithms
just sync        # core dependencies only
just sync-all    # also the vision and ml extras, needed for the full test suite
just check       # lock check, ruff, pyright, pytest
```

From the repository root the same recipes run as `just algorithms <recipe>`.

| Recipe | What it does |
|---|---|
| `sync` / `sync-all` | Install dependencies (core / core + extras) |
| `lint` | `ruff check` and `ruff format --check` |
| `fix` | Apply ruff fixes and formatting |
| `typecheck` | `pyright` in strict mode |
| `test` | `pytest` |
| `check` | All of the above plus `uv lock --check`. Run it before every commit |

## How a check works

A check is a class with two attributes and one method:

```python
from carat_algorithms.core import CheckResult, CheckStatus, ProductCard


class BrandValueCheck:
    """The brand value "Без товарного знака" is not allowed."""

    check_id = "brand_value"
    algorithm_version = 1

    def run(self, card: ProductCard) -> CheckResult:
        if card.brand is None:
            return self._result(CheckStatus.NOT_CHECKED, "BRAND_VALUE_MISSING", "Бренд не указан")
        if card.brand.strip().lower() == "без товарного знака":
            return self._result(CheckStatus.WARNING, "BRAND_VALUE_FORBIDDEN", 'Бренд "Без товарного знака" недопустим')
        return self._result(CheckStatus.PASS, "BRAND_VALUE_OK", "Бренд указан")

    def _result(self, status: CheckStatus, reason_code: str, explanation: str) -> CheckResult:
        return CheckResult(
            check_id=self.check_id,
            status=status,
            reason_code=reason_code,
            explanation=explanation,
            field_refs=("brand",),
            algorithm_version=self.algorithm_version,
        )
```

This example only shows the shape, not the real check

- `check_id` is a stable snake_case name. The frontend and stored results refer to it, so do not rename it.
- `algorithm_version` is an integer. Increase it by one whenever a change can give a different result for the
  same card: a new rule, a changed threshold, another model. Stored results keep the version they were made with,
  so you can still explain an old verdict after the rule changes.
- `field_refs` lists the card fields the verdict is based on, using the API names (`fullName`, `volume`).
  The frontend uses them to highlight the fields.

To make the backend run a check, add it to `get_checks()` in `src/carat_algorithms/core/registry.py`.

### Choosing a status

| Status | When |
|---|---|
| `PASS` | The rule ran and the card satisfies it |
| `WARNING` | The rule ran and found a likely problem |
| `REVIEW` | The rule cannot decide (ambiguous input, low confidence) and a person should look |
| `NOT_CHECKED` | Something the rule needs is missing: the field, a photo, or the card is out of scope |
| `ERROR` | The check crashed. The backend sets this status; a check never returns it |

A field set to `None` is absent from the card, which gives `NOT_CHECKED`. An empty string is a value the seller
entered, so a rule that needs text treats it as a finding.

When unsure, return `REVIEW`. Each false `WARNING` teaches users to ignore warnings.

The customer requirements (R1 to R8) live in [docs/requirements.md](../docs/requirements.md). Name the one your
check covers in the pull request description.

## Project layout

```
src/carat_algorithms/
  core/          ProductCard, CheckResult, CheckStatus, the Check protocol, the registry
  text/          checks on names and text attributes (volume, perfumery type, brand, ...)
  identifiers/   GTIN and other identifier validators
  vision/        photo checks: quality, background, barcode, OCR (need the vision extra)
tests/           mirrors src/; test data lives in tests/fixtures/
scripts/         developer tools such as evaluation against a labeled set; src/ never imports them
```

Each check gets its own subpackage, for example `text/volume/`, with its rules and parsing helpers.

## Checks

Every check in `src/carat_algorithms/core/registry.py`:

| `check_id` | What it checks |
|---|---|
| `gtin_format` | GTIN format |
| [`brand_value`](../docs/checks/brand_value.md) | Forbidden brand values |
| `trademark_consistency` | The brand matches the product name |
| `barcode_on_photo` | The barcode on the photos |
| `volume_vs_name` | The volume in the name matches the attribute |
| [`image_quality`](../docs/checks/image_quality.md) | Photo quality |
| [`image_origin`](../docs/checks/image_origin.md) | AI-generated photos (Community Forensics) |
| [`generated_photo`](../docs/checks/generated_photo.md) | AI-generated photos (Cogniflex models) |
| [`background`](../docs/checks/background.md) | Photo background and foreign objects |
| [`perfumery_type`](../docs/checks/perfumery_type.md) | Perfumery type in the name and attribute |
| `name_composition` | Name composition |
| [`hidden_characters`](../docs/checks/hidden_characters.md) | Invisible characters and mixed alphabets |
| [`ai_leakage`](../docs/checks/ai_leakage.md) | Leftovers of AI-written text |

## Dependencies

The core install is small (pydantic) so the backend and the tests start fast. Heavy libraries live in extras:

| Extra | For | Install |
|---|---|---|
| `vision` | Pillow, zxing-cpp, NumPy, OpenCV headless and ONNX Runtime (CPU) | `uv sync --extra vision` |
| `ml` | Model-based readers: EasyOCR on CPU torch | `uv sync --extra ml` |

Add a dependency with `uv add <package>` or `uv add --optional vision <package>`, and commit `uv.lock` with
`pyproject.toml`. Ask the team before adding anything that pulls in torch: it dominates the image size and memory.

## Tests

Tests use pytest. Rule tables go into `@pytest.mark.parametrize` with readable ids. When you fix a real mistake
from the Честный Знак catalog, add it as a named regression case.

Keep test data in `tests/fixtures/`. Images must be small (under 100 KB) or generated in the test.
Unit tests show that every rule works. Accuracy numbers (precision, recall) against a labeled set belong in
`scripts/` or `model/`.

## Model weights

Weights are never committed. Each model has its own directory `weights/<model-name>/` inside `algorithms/`, and
`weights/models.json` lists where its files come from. Only that manifest is in git. The backend passes the whole
`weights/` directory (`[weights] dir` in `backend/settings.toml`) to the checks, and docker mounts it. Checks never download anything
on their own.

| Directory | Used by | Source |
|---|---|---|
| `easyocr/` | `vision/ocr` (Russian and English text) | [EasyOCR releases](https://github.com/JaidedAI/EasyOCR/releases) |
| `isnet/` | `vision/background` | [rembg release](https://github.com/danielgatis/rembg/releases/tag/v0.0.0) |
| `trademark-consistency/` | `text/trademark_consistency` | [carat-team/trademark-consistency](https://huggingface.co/carat-team/trademark-consistency) |
| `image-origin/` | `vision/image_origin` | [carat-team/image-origin](https://huggingface.co/carat-team/image-origin) |
| `frame-classifier/` | no check yet | [carat-team/frame-classifier](https://huggingface.co/carat-team/frame-classifier) |
| `image-detector/` | `vision/generated_photo` | [cogniflex/image-detector](https://huggingface.co/cogniflex/image-detector) |
| `yunet/` | `vision/generated_photo` (face detection) | [opencv/face_detection_yunet](https://huggingface.co/opencv/face_detection_yunet), MIT |
| `perfume-type-classifier/` | `text/perfumery_type` | not uploaded yet, see [perfumery_type](../docs/checks/perfumery_type.md) |

### Downloading

```sh
just algorithms download-models
```

The script only needs `uv` (`uv run algorithms/scripts/download_models.py` works without `just`). Files that are
already up to date are kept.

The `carat-team` repositories are private. Join the organization on Hugging Face, then run `hf auth login` or put a
read token into `HF_TOKEN` in the root `.env` (`just` loads it). Without access the script still fetches EasyOCR and
ISNet, then stops.

### Uploading a model

1. Create a private repository: `hf repos create carat-team/<model-name> --private`.
2. Put the model files and a `README.md` into one folder. The README says what the model is, which check uses it,
   what data it was trained on and the SHA-256 of the files. A model derived from someone else's also needs its
   license file.
3. Upload it: `hf upload carat-team/<model-name> <folder> .`
4. Tag the upload, `v1` for the first one: `hf repos tag create carat-team/<model-name> v1 --revision <commit hash>`.
5. Put the commit hash from the output into `revision` in `weights/models.json`. Pin the hash, not the tag: a tag
   can be moved.

To replace a model, repeat steps 3-5 with the next tag and bump `algorithm_version` of the check that uses it.

The script skips `*.md`, `*.py`, `requirements.txt` and `.gitattributes`, so a repository may keep notes and helper
scripts next to the weights.

### Adding a model

1. Name the directory in lowercase with hyphens. For our models it matches the repository name
   (`carat-team/image-origin` -> `image-origin/`), for third-party ones the model or library (`isnet`, `easyocr`).
2. Add it to `weights/models.json` under that name:

   ```json
   "my-model": {"repo": "carat-team/my-model", "revision": "<commit hash>"},
   "third-party": {"files": {"model.onnx": {"url": "https://...", "sha256": "..."}}}
   ```

   A `url` ending in `.zip` is unpacked, and the checksum applies to the extracted file.
3. Set `WEIGHTS_SUBDIRECTORY` next to the model code to the same name.
4. Add a row to the table above.
