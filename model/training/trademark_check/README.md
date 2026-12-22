# Trademark consistency research (Taiga #131, continuation of #28)

Goal: detect possible disagreement between a declared trademark and a perfumery product name. The deployed check lives in `algorithms/`; this directory is research-only. The model is ML v3-C (algorithm version 1).

## Data and environment

- Source: customer-supplied Honest Sign perfumery catalog, `perfumery_brands.csv` (1,494,163 rows; fields `brand`, `text`, `brand_in_text`). Access: [team data source](https://disk.yandex.ru/d/6OHrXdOhztIFCw).
- The two manually labeled samples, `manual_evaluation.csv` and `manual_evaluation_v3.csv`, contain 100 rows each; obtain the original files from the team through its authorized data-sharing channel. They must contain `brand`, `text`, `manual_label` (`MATCH`, `MISMATCH`, `UNCERTAIN`). Do not publish these files. The exact files are required to reproduce the reported manual evaluation.
- Python 3.12; dependencies pinned in `requirements.txt` from the supplied training environment. Keep the same library versions and input row order. The later sample was selected separately; use the saved labels rather than re-sampling it with a different pandas version.
- Historical training: seed 42, original seven aliases (`reference_v1.py`); exact normalization uses NFKC, casefold, replacement of ё with е and separation of non-word characters. Positive weak labels and statistical associations are derived from folds 0–5 only. Split by `pandas.util.hash_pandas_object(normalized_title, index=False) % 10` before association discovery: folds 0–5 for TF-IDF and Naive Bayes, 6–7 for binary Logistic Regression, 8–9 for synthetic testing. The first manual sample was excluded from training by normalized title. Near-duplicate perfume names may still cross folds. The second manual sample was selected later from folds 8–9; it was not used for fitting but was used to compare decision strategies.
- TF-IDF: character n-grams 2–5, sublinear TF, min_df=2, max_features=40000; MultinomialNB alpha=0.015; binary classifier: StandardScaler + LogisticRegression(max_iter=300, random_state=42). Per-brand profile cap 400, minimum 60 exact training titles. Negative pairs are simulated, not confirmed customer violations.

## Reproduction

Run from the repository root in an isolated Python 3.12 environment (Windows PowerShell example). Put authorized input data in `local_data/trademark_check/`; keep all generated artifacts there and out of Git.

```powershell
uv venv --python 3.12 model/training/trademark_check/.venv
uv pip sync --python model/training/trademark_check/.venv/Scripts/python.exe model/training/trademark_check/requirements.txt
$py = 'model/training/trademark_check/.venv/Scripts/python.exe'
& $py model/training/trademark_check/train.py --data local_data/trademark_check/perfumery_brands.csv --manual local_data/trademark_check/manual_evaluation.csv --output local_data/trademark_check/reproduced.joblib --per-brand-cap 400
& $py model/training/trademark_check/evaluate.py --weights local_data/trademark_check/reproduced.joblib --manual local_data/trademark_check/manual_evaluation.csv --manual local_data/trademark_check/manual_evaluation_v3.csv --output local_data/trademark_check/evaluation.json
& $py model/training/trademark_check/export_model.py --weights local_data/trademark_check/reproduced.joblib --output local_data/trademark_check/exported/model.json --manual local_data/trademark_check/manual_evaluation.csv --manual local_data/trademark_check/manual_evaluation_v3.csv --decisions local_data/trademark_check/parity_reference.json
```

On Linux use `.venv/bin/python` instead of `.venv/Scripts/python.exe`. The export is also possible without the manual samples: omit both `--manual` flags and `--decisions`. Only load trusted Joblib artifacts (pickle-based format). `train.py` reproduces the historical baseline training procedure; `evaluate.py` compares baseline and final strategies on the same weights. The baseline reference is reconstructed from the saved source listing in the research notebook; the final reference is the original v3-C detector with type annotations and formatting. No external `inference/` module is needed. Exported JSON does not require sklearn at runtime.

To compare portable inference against the generated reference decisions, place the *reproduced* JSON at `local_data/trademark_check/exported_weights/trademark-consistency/model.json` (copy it there), then run:

```powershell
uv run --project algorithms --locked python model/training/trademark_check/check_trademark_parity.py --weights-dir local_data/trademark_check/exported_weights --decisions local_data/trademark_check/parity_reference.json
```

To reproduce the mass-scan status counts (optional, not a labeled quality test):

```powershell
& $py model/training/trademark_check/evaluate.py --weights local_data/trademark_check/reproduced.joblib --data local_data/trademark_check/perfumery_brands.csv --output local_data/trademark_check/full_scan.json
```

## Final decision strategy and results

The model score is not a calibrated probability. Baseline match/mismatch thresholds are 0.8/0.2; minimum brand evidence 0.25 and margin 0.10. For an unknown/missing brand, v3-C requires a score at most 0.2, evidence at least 0.65, margin at least 0.35 and lexical similarity below 0.25, plus direct text support for a different candidate. Text confirmation uses extra Latin accent folding, token boundaries and the nine final aliases. Generic names and insufficient evidence yield REVIEW; the portable interface maps MATCH to PASS and MISMATCH to WARNING. These conservative thresholds were selected by comparison of research variants, not calibration on an untouched independent test set.

Historical results (not a new run): two labeled samples, 200 rows, 171 unambiguous (142 MATCH, 29 MISMATCH). Metrics exclude UNCERTAIN; recall counts MISMATCH sent to REVIEW as not automatically found. Approximate 95% Wilson intervals describe sampling uncertainty only, not selection bias.

| Metric | Baseline v1 | Final v3-C | Final 95% interval |
|---|---:|---:|---:|
| Coverage | 63.16% | 44.44% (76/171) | 37.20–51.93% |
| Accuracy among automatic decisions | 81.48% | 100% (76/76) | 95.19–100% |
| MISMATCH precision | 53.49% | 100% (10/10) | 72.25–100% |
| MISMATCH recall | 79.31% | 34.48% (10/29) | 19.94–52.65% |
| MISMATCH F1 | 63.89% | 51.28% | — |

Full historical scan: MATCH 506,041; MISMATCH 90,690; REVIEW 897,432 (1,494,163 rows). These counts are not ground-truth violations. Original export parity: 208/208. The manual samples were used to select or compare strategies, so the results must not be presented as independent validation. Unknown brands, references to inspired fragrances and similar titles remain limitations. The check is for triage, not automatic rejection.

## Published weights

- File: `algorithms/weights/trademark-consistency/model.json` (approximately 80.97 MiB).
- Source: [carat-team/trademark-consistency](https://huggingface.co/carat-team/trademark-consistency), fetched by
  `just algorithms download-models`.
- SHA-256: `954baecc187c8a844f2a66ff9544c322364352f6eb1473ce3146e17a101a3be7`.
- MD5: `e48dde9b2e69401ffca5fac68e3c4516`.
- The existing artifact was exported without retraining. A reproduced artifact should be checked against the historical results; byte-for-byte identity is not assumed until verified. Do not commit weights, CSVs or reference decisions in the feature branch.
