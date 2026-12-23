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

## Brand value check

`BrandValueCheck` validates `ProductCard.brand` independently of the product category. It compares the whole
normalized field with explicitly configured stop phrases. It does not search inside a brand, determine whether a
trademark is registered or reject an unfamiliar brand.

Normalization applies Unicode NFKC, `casefold`, trimming and whitespace collapsing. Punctuation is preserved.
The canonical value `Без товарного знака` is allowed by this implementation and is checked before configured rules.

The registry creates the check without a stop list. Until the team approves and supplies that list, an ordinary
non-empty brand returns `NOT_CHECKED / BRAND_VALUE_CONFIG_MISSING`. Preliminary candidates are not imported into
the runtime configuration.

An application can supply approved rules explicitly:

```python
from carat_algorithms.core import CheckConfig, get_checks
from carat_algorithms.text.brand_value import BrandValueCheck, BrandValueConfig, ForbiddenBrandValue

brand_value_config = BrandValueConfig(
    forbidden_values=(
        ForbiddenBrandValue("approved exact-only value"),
        ForbiddenBrandValue("approved fuzzy value", max_distance=0.05),
    )
)
check = BrandValueCheck(brand_value_config)
registered_checks = get_checks(check_config=CheckConfig(brand_value_config=brand_value_config))
```

The proposed V1 list requires an even more explicit import because it is not approved:

```python
from carat_algorithms.core import CheckConfig, get_checks
from carat_algorithms.text.brand_value.proposed import build_proposed_brand_value_config_v1

checks = get_checks(
    check_config=CheckConfig(brand_value_config=build_proposed_brand_value_config_v1())
)
```

`max_distance=None` means exact comparison only. This is the safe default for short values. A configured threshold
uses Jaro-Winkler distance, where `0` is identical and larger values are less similar. Thresholds are per phrase;
there is no shared default threshold. The distance scale and prefix weight `0.1` follow the
[RapidFuzz JaroWinkler normalized distance definition](https://rapidfuzz.github.io/RapidFuzz/Usage/distance/JaroWinkler.html),
but the implementation is local and adds no runtime dependency. Tests include the published `MARTHA` / `MARHTA`
control pair from the
[Winkler comparison table](https://www.niss.org/sites/default/files/winkler-presentation.pdf).

| Reason code | Status | Condition |
|---|---|---|
| `BRAND_VALUE_MISSING` | `NOT_CHECKED` | `brand` is absent |
| `BRAND_VALUE_EMPTY` | `WARNING` | `brand` is empty after normalization |
| `BRAND_VALUE_CANONICAL` | `PASS` | canonical `Без товарного знака` |
| `BRAND_VALUE_CONFIG_MISSING` | `NOT_CHECKED` | approved stop list is not configured |
| `BRAND_VALUE_FORBIDDEN` | `WARNING` | exact match with a configured stop phrase |
| `BRAND_VALUE_SIMILAR` | `REVIEW` | distance is within that phrase's configured threshold |
| `BRAND_VALUE_OK` | `PASS` | configured rules ran and found no match |

`PASS` only means that this check found no configured forbidden value. It does not confirm the legal status of a
brand. A similar match is sent to review and does not modify the card.

Explanations for empty and exactly forbidden values recommend the canonical fallback `Без товарного знака` when
the product has no trademark. A similar-value explanation keeps the submitted value, matched stop phrase,
distance and threshold, and presents the same fallback as a conditional manual-review recommendation.

### Preliminary candidates

`PROPOSED_BRAND_STOP_PHRASES_V1` is proposed for review and has not been approved by the team. It is kept in
`text.brand_value.proposed`, is not re-exported from `text.brand_value`, and is not runtime configuration unless a
caller explicitly builds and passes it. Source `A` means the task author's working hypothesis; source `X` means
the supplied export `Косметика и парфюмерия (все атрибуты).xlsx`. Counts use its three non-overlapping general
sheets, normalize case and whitespace, and keep punctuation.

| Proposed phrase | Count | Source | Mode | Preliminary max distance |
|---|---:|---|---|---:|
| `отсутствует` | 20135 | A, X | Jaro-Winkler | 0.07 |
| `нет товарного знака` | 5205 | X | Jaro-Winkler | 0.06 |
| `без бренда` | 1154 | A, X | Jaro-Winkler | 0.05 |
| `без торговой марки` | 5 | A, X | Jaro-Winkler | 0.05 |
| `без товарной марки` | 9 | X | Jaro-Winkler | 0.05 |
| `товарный знак отсутствует` | 19 | A, X | Jaro-Winkler | 0.06 |
| `нет` | 2230 | A, X | Exact | - |
| `без знака` | 2069 | X | Exact | - |
| `без тм` | 100 | A, X | Exact | - |
| `без тз` | 83 | X | Exact | - |
| `нет бренда` | 13 | X | Exact | - |
| `не указан` | 0 | A | Exact | - |
| `не указано` | 2 | X | Exact | - |
| `без марки` | 0 | A | Exact | - |
| `б/н` | 0 | A | Exact | - |
| `no brand` | 1 | A, X | Exact | - |
| `no name` | 14 | A, X | Exact | - |
| `noname` | 3 | A, X | Exact | - |
| `честный знак` | 289 | A, X | Exact | - |
| `-` | 144 | X | Exact | - |
| `n/a` | 6 | X | Exact | - |
| `none` | 1 | X | Exact | - |
| `нет в справочнике` | 5 | X | Exact | - |
| `без названия бренда` | 10 | X | Exact | - |
| `без указания бренда` | 11 | X | Exact | - |
| `товарного знака нет` | 1 | X | Exact | - |

The canonical value `без товарного знака` occurs 23277 times and remains allowed. Its spelling variants are a
separate review problem and are not stop phrases. Ambiguous values such as `noname pr`, observed 130 times, are not
included in V1.

The supplied CSV contains 47 malformed multiline `brand` records caused by unclosed quoting. Some values absorb
subsequent product rows and reach 31460 characters. These records were not silently repaired and were excluded as
a source of authoritative frequencies. The XLSX source has 37 multiline brand cells and a maximum brand length of
200 characters.

Jaro-Winkler is spelling similarity, not semantic matching. A shared fuzzy threshold is unsafe: for example,
`нет` and `не` have distance about `0.0889`, while `noname` and the possible brand `Noeme` have distance about
`0.1422`. Short stop phrases should remain exact-only unless separately evaluated against labeled data.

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
| `perfume-type-classifier/` | `text/perfumery_type` | not uploaded yet, see [below](#perfume-type-classifier) |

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

## Perfume type classifier

`PerfumeryTypeCheck` version 2 runs the model only when explicit type markers are absent.
The model is not on Hugging Face yet: copy `model.json` into `weights/perfume-type-classifier/` by hand. Missing
weights give `NOT_CHECKED`.
Source: local export from customer data supplied by the team, obtained from the model author.
SHA-256: `e76147233321191f173554b540b5bfdaf672e718262fa426fb07b3f1a9251800`.
See [training and export](../model/training/perfume_type_classifier/README.md)
for preprocessing, thresholds, reproduction, CPU measurements and limitations.

## Photo origin (Taiga #99)

ImageOriginCheck runs a local Community Forensics Frontier ViT-S/16 classifier.
It decodes JPEG, PNG or WebP to RGB, resizes the shorter edge to 440 px, takes
one 384 px center crop and applies ImageNet normalization. It uses one lazy
ONNX Runtime CPU session with one inference thread. The check analyzes pixels.

- WARNING / IMAGE_ORIGIN_AI_SIGNAL: the model reached the reference logit
  threshold 1.359375. Send the finding to manual review.
- REVIEW / IMAGE_ORIGIN_INCONCLUSIVE: the available photos yielded no strong signal.
- REVIEW / IMAGE_ORIGIN_UNSUPPORTED_PHOTO: an image could not be decoded or is
  animated, below 224 px on the short edge, above 12 MP, or wider than 8:1 in either orientation.
- NOT_CHECKED / IMAGE_ORIGIN_NO_PHOTOS or IMAGE_ORIGIN_WEIGHTS_MISSING: upload a
  photo or provision model weights. A damaged or unexpected model file is an operational failure.

The INT8 artifact is downloaded into
`<WEIGHTS_DIR>/image-origin/community-forensics-frontier-int8.onnx`. It is our build of
[Community Forensics Frontier, immutable revision](https://huggingface.co/Thermostatic/community-forensics-frontier-detector-2026-08/tree/16db135220b318d811b207db576d90368980b595).
The expected INT8 SHA-256 is
6c5720f444c400bdfd8bf369ae151de7b736d6749a9ec72da343fb392cafe4eb
(22,922,295 bytes). The separate weight build uses ONNX 1.22.0, ONNX Runtime
1.31.1, per-channel dynamic INT8 quantization of 48 constant-weight MatMul
operations and reduced-range weights. The runtime uses the existing vision extra.

The threshold comes from the upstream model. Validate its behavior on labeled
Carat cards before using the result beyond manual triage. A classifier signal
is statistical. It can miss generated areas or fire on camera photos.

## Photo quality preprocessing

`ImageQualityCheck` version 3 applies EXIF orientation, composites transparency on
white, and bounds the working image to 1024 pixels before creating composite and BGR
copies. JPEG draft decoding reduces the source buffer where supported; PNG still
needs its source pixels decoded; palette/binary/16-bit modes and color-key alpha are normalized before filtered resizing. Resolution uses the original oriented dimensions,
not the working copy. Existing metric thresholds are retained. Findings include
the photo number, original dimensions, measured value and configured reference
values. Known malformed-image decoder and OpenCV errors return REVIEW per photo;
unexpected runtime/resource failures remain ERROR from the backend runner.

### Background segmentation

`get_checks(weights_dir)` registers `background` and reads
`<weights_dir>/isnet/isnet-general-use.onnx` lazily. The backend passes
`settings.weights.dir` (configured by `WEIGHTS_DIR`). With no model installed,
the check returns `NOT_CHECKED` / `BACKGROUND_WEIGHTS_MISSING`; it never downloads weights.

- Source: [rembg ISNet general-use release](https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx).
- Filename: `isnet-general-use.onnx`; target: `weights/isnet/isnet-general-use.onnx`.
- MD5 published by rembg: `fc16ebd8b0c10d971d3513d564d01e29`.
- SHA256 verified during migration: `60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a`.

Version 2 uses CPU ISNet with RGB Lanczos 1024x1024 preprocessing from rembg's
`DisSession`: divide by the image maximum and subtract 0.5, normalize the output
mask to 0..255, then resize to the working image. Analysis uses an RGB copy with
long side at most 512, EXIF orientation applied and transparency on white.
Masks use threshold 127. Components at least 10% of the largest are parts of the
product (for example bottle and box); smaller objects covering at least 0.5%
of the frame are foreign. A quadratic Lab background model permits soft gradients;
the original delta-E thresholds (10 and 25), 95% uniformity and 2% maximum edge
density are retained. Clean, noisy/foreign, and undecidable photos map to
`PASS`, `WARNING`, and `REVIEW`; a warning takes precedence across photos.

`vision.background.cutout.cutout_product(image, mask)` preserves the original
pure product crop helper with soft alpha. Publishing edited photos through an
API is a separate task; this PR uses the existing card-check endpoint.
The old Java/gRPC implementation is replaced, not run alongside the Python backend.

Version 2 bounds the image before white compositing and subsequent RGB copies,
using JPEG draft decoding where supported. Palette/binary/16-bit sources and color-key alpha are converted
before filtered resizing, preserving the same model input for identical pixels.
PNG still needs its source pixels decoded. Known malformed EXIF/image errors
return REVIEW for the affected photo; the final finding names its photo position.
An installed but broken model remains an operational ERROR from the runner,
rather than being reported as an absent model. Geometry/color diagnostics and the
cutout helper are retained for research and the follow-up photo-editing task.

## Checks ported from Cogniflex (Taiga #108)

Statuses and reason codes of the three checks ported from Cogniflex. They read `fullName` and `brand` (text) or the
photos; the text checks need no extras or weights.

| Check | Status | Reason code | When |
|---|---|---|---|
| `hidden_characters` (T5-T7) | WARNING | `HIDDEN_CHARACTERS_PAYLOAD` | Tag characters, 2+ variation selectors or 4+ zero-width characters in a row |
| | WARNING | `HIDDEN_CHARACTERS_INVISIBLE` | Zero-width characters, soft hyphen, BOM, bidi controls, control characters |
| | WARNING | `HIDDEN_CHARACTERS_HOMOGLYPH` | A word mixes alphabets with lookalike letters (`Chаnel` with a Cyrillic `а`) |
| | REVIEW | `HIDDEN_CHARACTERS_MIXED_SCRIPT` | A word mixes alphabets with letters that do not look alike (`EDPдухи`) |
| `ai_leakage` (T1-T4, T13, T14) | WARNING | `AI_LEAKAGE_ASSISTANT_PHRASE` | "как языковая модель", "as an AI language model" |
| | WARNING | `AI_LEAKAGE_SCAFFOLD` | "Конечно!", "Вот несколько вариантов", "Надеюсь, это поможет" |
| | WARNING | `AI_LEAKAGE_PLACEHOLDER` | `[Название бренда]`, `{brand}`, `XX мл`, lorem ipsum |
| | REVIEW | `AI_LEAKAGE_FORMATTING` | Markdown or emoji (`Extended_Pictographic` without the (c), (r) and TM signs) |
| `generated_photo` | WARNING | `GENERATED_PHOTO_SIGNAL` | The first photo a Cogniflex ResNet18 classifies as generated |
| | REVIEW | `GENERATED_PHOTO_INCONCLUSIVE` / `_UNSUPPORTED_PHOTO` | No signal; or a photo that cannot be decoded or is above 12 MP |

The `ai_leakage` patterns are in `text/ai_leakage/data/*.txt`, one regular expression per line. `generated_photo`
picks the faces model when YuNet finds a face (Cogniflex used an OpenCV Haar cascade, which OpenCV 5 no longer
has). Its models were measured in Cogniflex, not on Carat cards, so a signal is a reason for manual review.
