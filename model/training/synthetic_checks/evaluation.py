"""Train-only feature fitting, validation selection and source-group bootstrap metrics."""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from pathlib import Path
from typing import Any, cast

import joblib
import numpy as np
import scipy.sparse as sparse
from carat_algorithms.core import ProductCard, get_checks
from carat_algorithms.core.check import Check
from carat_algorithms.core.config import CheckConfig
from carat_algorithms.text.brand_value.config import BrandValueConfig, ForbiddenBrandValue
from sklearn import metrics as sklearn_metrics
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.preprocessing import MaxAbsScaler

from data import digest, write_json
from features import feature_rows, visible_text
from selection import MODEL_DECISIONS, RETAINED_MODEL_TASKS
from synthesis import FORBIDDEN, TASKS, Task

logger = logging.getLogger(__name__)


def metrics(labels: np.ndarray, predicted: np.ndarray, scores: np.ndarray | None = None) -> dict[str, Any]:
    tp = int(((labels == 1) & (predicted == 1)).sum())
    fp = int(((labels == 0) & (predicted == 1)).sum())
    fn = int(((labels == 1) & (predicted == 0)).sum())
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = 2 * tp / max(1, 2 * tp + fp + fn)
    result: dict[str, Any] = {
        "n": int(len(labels)),
        "positives": int(labels.sum()),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "balanced_accuracy": float(cast(Any, sklearn_metrics).balanced_accuracy_score(labels, predicted)),
        "confusion_tn_fp_fn_tp": cast(Any, sklearn_metrics)
        .confusion_matrix(labels, predicted, labels=[0, 1])
        .ravel()
        .tolist(),
    }
    if scores is not None and len(set(labels)) == 2:
        result.update(
            roc_auc=float(cast(Any, sklearn_metrics).roc_auc_score(labels, scores)),
            pr_auc=float(cast(Any, sklearn_metrics).average_precision_score(labels, scores)),
        )
    return result


def bootstrap(labels: np.ndarray, predicted: np.ndarray, groups: list[str], seed: int) -> dict[str, list[float]]:
    unique = {group: index for index, group in enumerate(sorted(set(groups)))}
    cells = np.zeros((len(unique), 4), dtype=int)
    for label, prediction, group in zip(labels, predicted, groups, strict=True):
        cells[unique[group], int(label) * 2 + int(prediction)] += 1
    rng = np.random.default_rng(seed)
    draws = cells[rng.integers(0, len(cells), size=(300, len(cells)))].sum(axis=1)
    _, fp, fn, tp = draws.T
    precision = tp / np.maximum(1, tp + fp)
    recall = tp / np.maximum(1, tp + fn)
    f1 = 2 * tp / np.maximum(1, 2 * tp + fp + fn)
    return {
        name: np.quantile(values, [0.025, 0.975]).tolist()
        for name, values in (("precision", precision), ("recall", recall), ("f1", f1))
    }


def select_threshold(labels: np.ndarray, scores: np.ndarray) -> tuple[float, float]:
    candidates = [
        (float(metrics(labels, (scores >= threshold).astype(int))["f1"]), float(threshold))
        for threshold in np.linspace(0.05, 0.95, 37)
    ]
    best_f1, threshold = max(candidates, key=lambda pair: (pair[0], -abs(pair[1] - 0.5)))
    return threshold, best_f1


def configured_checks(weights_dir: Path) -> dict[str, Check]:
    config = CheckConfig(brand_value_config=BrandValueConfig(tuple(ForbiddenBrandValue(value) for value in FORBIDDEN)))
    return {check.check_id: check for check in get_checks(weights_dir, check_config=config)}


def algorithm_predictions(check: Check, samples: list[dict[str, Any]], artifacts: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for sample in samples:
        card = ProductCard.model_validate(sample["attributes"])
        try:
            result = check.run(card)
            findings.append(
                {
                    "status": result.status.value,
                    "reason_code": result.reason_code,
                    "algorithm_version": result.algorithm_version,
                }
            )
        except Exception as error:
            # Research batch records failures like CheckRunner; no product payload or traceback in logs.
            findings.append({"status": "ERROR", "reason_code": "CHECK_CRASHED", "exception_type": type(error).__name__})
    return findings


def compare(
    task: Task,
    samples: list[dict[str, Any]],
    features: list[dict[str, float]],
    artifacts: Path,
    results: Path,
    check: Check | None,
    seed: int,
) -> dict[str, Any]:
    clean_train_indices = [index for index, sample in enumerate(samples) if sample["split"] == "train"]
    train_indices = [index for index, sample in enumerate(samples) if sample["split"] in ("train", "train_raw")]
    validation_indices = [
        index for index, sample in enumerate(samples) if sample["split"] in ("validation", "validation_raw")
    ]
    vectorizer: Any = DictVectorizer(sparse=True)
    train_numeric: Any = vectorizer.fit_transform([features[index] for index in train_indices])
    scaler: Any = MaxAbsScaler()
    scaler.fit(train_numeric)
    all_numeric: Any = scaler.transform(vectorizer.transform(features)).tocsr()
    labels = np.asarray([sample["label"] for sample in samples], dtype=int)
    train_labels = labels[train_indices]
    validation_labels = labels[validation_indices]
    texts = [visible_text(sample) for sample in samples]
    char_vectorizer: Any = None
    candidates: list[dict[str, Any]] = []
    started = time.perf_counter()
    trees: Any = ExtraTreesClassifier(
        n_estimators=140, max_depth=18, min_samples_leaf=2, random_state=seed, n_jobs=4, class_weight="balanced"
    )
    trees.fit(all_numeric[clean_train_indices], labels[clean_train_indices])
    tree_scores = trees.predict_proba(all_numeric)[:, 1]
    threshold, validation_f1 = select_threshold(validation_labels, tree_scores[validation_indices])
    candidates.append(
        {
            "name": "ExtraTrees_clean_training",
            "model": trees,
            "scores": tree_scores,
            "threshold": threshold,
            "validation_f1": validation_f1,
            "training_seconds": time.perf_counter() - started,
            "char_vectorizer": None,
        }
    )
    if len(train_indices) != len(clean_train_indices):
        started = time.perf_counter()
        augmented: Any = ExtraTreesClassifier(
            n_estimators=140, max_depth=18, min_samples_leaf=2, random_state=seed, n_jobs=4, class_weight="balanced"
        )
        augmented.fit(all_numeric[train_indices], train_labels)
        augmented_scores = augmented.predict_proba(all_numeric)[:, 1]
        threshold, validation_f1 = select_threshold(validation_labels, augmented_scores[validation_indices])
        candidates.append(
            {
                "name": "ExtraTrees_raw_augmented",
                "model": augmented,
                "scores": augmented_scores,
                "threshold": threshold,
                "validation_f1": validation_f1,
                "training_seconds": time.perf_counter() - started,
                "char_vectorizer": None,
            }
        )
    if task.check_id not in ("gtin_format", "field_limits", "tnved_type"):
        started = time.perf_counter()
        char_vectorizer = TfidfVectorizer(
            analyzer="char", ngram_range=(2, 5), max_features=35_000, min_df=2, sublinear_tf=True
        )
        char_vectorizer.fit([texts[index] for index in train_indices])
        combined: Any = cast(Any, sparse).hstack([all_numeric, char_vectorizer.transform(texts)], format="csr")
        linear: Any = SGDClassifier(
            loss="log_loss", alpha=0.0001, max_iter=1000, tol=1e-4, class_weight="balanced", random_state=seed
        )
        linear.fit(combined[train_indices], train_labels)
        linear_scores = linear.predict_proba(combined)[:, 1]
        threshold, validation_f1 = select_threshold(validation_labels, linear_scores[validation_indices])
        candidates.append(
            {
                "name": "Char_TFIDF_SGD_plus_numeric",
                "model": linear,
                "scores": linear_scores,
                "threshold": threshold,
                "validation_f1": validation_f1,
                "training_seconds": time.perf_counter() - started,
                "char_vectorizer": char_vectorizer,
            }
        )
    for candidate in candidates:
        candidate["training_rows"] = (
            len(clean_train_indices) if candidate["name"] == "ExtraTrees_clean_training" else len(train_indices)
        )
    selected = max(candidates, key=lambda item: (item["validation_f1"], item["name"] == "ExtraTrees_clean_training"))
    model_directory = artifacts / "models" / task.check_id
    model_directory.mkdir(parents=True, exist_ok=True)
    model_path = model_directory / "model.joblib"
    bundle = {
        "format_version": 1,
        "task": task.check_id,
        "classifier": selected["model"],
        "dict_vectorizer": vectorizer,
        "scaler": scaler,
        "char_vectorizer": selected["char_vectorizer"],
        "threshold": selected["threshold"],
        "input_schema": ["attributes"],
        "seed": seed,
    }
    cast(Any, joblib).dump(bundle, model_path, compress=3)
    report: dict[str, Any] = {
        "task": task.check_id,
        "requirement": task.requirement,
        "implemented": task.implemented,
        "scope": task.scope,
        "policy": task.policy,
        "model": selected["name"],
        "selection": "Best validation F1; threshold chosen on validation only; test never selects a model",
        "threshold": selected["threshold"],
        "train_n": len(clean_train_indices) if selected["name"] == "ExtraTrees_clean_training" else len(train_indices),
        "available_training_pool_n": len(train_indices),
        "clean_train_n": len(clean_train_indices),
        "validation_n": len(validation_indices),
        "candidates": [
            {key: value for key, value in candidate.items() if key not in ("model", "scores", "char_vectorizer")}
            for candidate in candidates
        ],
        "model_bytes": model_path.stat().st_size,
        "sha256": digest(model_path),
        "splits": {},
    }
    prediction_rows: list[dict[str, Any]] = []
    for split in ("test", "test_raw", "challenge"):
        indices = [index for index, sample in enumerate(samples) if sample["split"] == split]
        if not indices:
            continue
        selected_samples = [samples[index] for index in indices]
        truth = labels[indices]
        scores = selected["scores"][indices]
        predictions = (scores >= selected["threshold"]).astype(int)
        measured = metrics(truth, predictions, scores)
        measured["group_bootstrap_95ci"] = bootstrap(
            truth, predictions, [sample["source_group"] for sample in selected_samples], seed
        )
        baseline: dict[str, Any] | None = None
        statuses: list[dict[str, Any]] = []
        if check is not None:
            started = time.perf_counter()
            statuses = algorithm_predictions(check, selected_samples, artifacts)
            elapsed = time.perf_counter() - started
            counts = dict(Counter(finding["status"] for finding in statuses))
            decided = np.asarray([finding["status"] in ("PASS", "WARNING") for finding in statuses], dtype=bool)
            warnings = np.asarray([finding["status"] == "WARNING" for finding in statuses], dtype=int)
            baseline = {
                "status_counts": counts,
                "decided_coverage": float(decided.mean()),
                "seconds": elapsed,
                "warning_detection_on_all": metrics(truth, warnings),
                "decided_only": metrics(truth[decided], warnings[decided]) if decided.any() else None,
            }
            measured["delta_f1_vs_algorithm_warning_policy"] = (
                measured["f1"] - baseline["warning_detection_on_all"]["f1"]
                if baseline["decided_coverage"] > 0
                else None
            )
        for offset, index in enumerate(indices):
            prediction_rows.append(
                {
                    "case_id": samples[index]["case_id"],
                    "split": split,
                    "label": int(truth[offset]),
                    "score": float(scores[offset]),
                    "prediction": int(predictions[offset]),
                    "mutation": samples[index]["mutation"],
                    "algorithm": statuses[offset] if statuses else None,
                }
            )
        ablation = {
            candidate["name"]: metrics(
                truth,
                (candidate["scores"][indices] >= candidate["threshold"]).astype(int),
                candidate["scores"][indices],
            )
            for candidate in candidates
        }
        report["splits"][split] = {"model": measured, "algorithm": baseline, "ablation": ablation}
    with (artifacts / f"predictions_{task.check_id}.jsonl").open("w", encoding="utf-8") as target:
        for row in prediction_rows:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
    report["retained_model"] = task.check_id in RETAINED_MODEL_TASKS
    report["model_decision"] = MODEL_DECISIONS[task.check_id]
    write_json(results / f"metrics_{task.check_id}.json", report)
    return report


def run_all(
    samples: list[dict[str, Any]],
    artifacts: Path,
    results: Path,
    weights_dir: Path,
    seed: int = 42,
    only_tasks: set[str] | None = None,
) -> list[dict[str, Any]]:
    if only_tasks and not only_tasks <= RETAINED_MODEL_TASKS:
        raise ValueError("Training is restricted to retained text-research candidates")
    checks = configured_checks(weights_dir)
    reports: list[dict[str, Any]] = []
    for task in TASKS:
        if task.check_id not in RETAINED_MODEL_TASKS:
            continue
        if only_tasks is not None and task.check_id not in only_tasks:
            continue
        selected_samples = [sample for sample in samples if sample["task"] == task.check_id]
        logger.info("Extracting / training %s", task.check_id)
        rows = feature_rows(selected_samples, artifacts)
        report = compare(task, selected_samples, rows, artifacts, results, checks.get(task.check_id), seed)
        reports.append(report)
        logger.info(
            "Finished %s: test F1=%.3f, challenge F1=%.3f",
            task.check_id,
            report["splits"]["test"]["model"]["f1"],
            report["splits"]["challenge"]["model"]["f1"],
        )
    if (results / "metrics.json").is_file():
        previous = json.loads((results / "metrics.json").read_text(encoding="utf-8"))
        lookup = {report["task"]: report for report in previous}
        lookup.update({report["task"]: report for report in reports})
        reports = [lookup[task.check_id] for task in TASKS if task.check_id in lookup]
    for report in reports:
        report["retained_model"] = report["task"] in RETAINED_MODEL_TASKS
        report["model_decision"] = MODEL_DECISIONS[report["task"]]
        if not report["retained_model"]:
            report["status"] = "historical_rejected_experiment"
    write_json(results / "metrics.json", reports)
    return reports
