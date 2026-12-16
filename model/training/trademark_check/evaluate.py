"""Evaluate the historical and final decision strategies on local labeled data or scan a CSV."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from math import sqrt
from pathlib import Path
from typing import Any

import pandas as pd

from reference_v1 import TrademarkMLDetector as Baseline
from reference_v3c import TrademarkMLDetector as Final

LABELS = ('MATCH', 'MISMATCH', 'UNCERTAIN')
STATUSES = ('MATCH', 'MISMATCH', 'REVIEW')


def wilson(success: int, total: int) -> list[float] | None:
    """Approximate 95% Wilson interval for a binomial proportion."""
    if not total:
        return None
    z = 1.959963984540054
    p = success / total
    den = 1 + z * z / total
    center = (p + z * z / (2 * total)) / den
    radius = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / den
    return [max(0.0, center - radius), min(1.0, center + radius)]


def metrics(labels: list[str], predictions: list[str]) -> dict[str, Any]:
    matrix = {label: dict.fromkeys(STATUSES, 0) for label in LABELS}
    for actual, predicted in zip(labels, predictions, strict=True):
        matrix[actual][predicted] += 1
    tp = matrix['MISMATCH']['MISMATCH']
    fp = matrix['MATCH']['MISMATCH']
    fn = matrix['MISMATCH']['MATCH'] + matrix['MISMATCH']['REVIEW']
    correct = tp + matrix['MATCH']['MATCH']
    n = sum(sum(matrix[label].values()) for label in LABELS[:2])
    decided = sum(matrix[label][status] for label in LABELS[:2] for status in STATUSES[:2])
    counts = {'coverage': (decided, n), 'accuracy_decided': (correct, decided),
              'precision_mismatch': (tp, tp + fp), 'recall_mismatch': (tp, tp + fn)}
    return {'matrix': matrix, 'n_labeled': n, 'n_decided': decided,
            'metrics': {k: {'value': s / t if t else None, 'n': t,
                            'wilson_95': wilson(s, t)} for k, (s, t) in counts.items()},
            'f1_mismatch': 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            'uncertain_to_review': matrix['UNCERTAIN']['REVIEW']}


def evaluate(weights: Path, manuals: list[Path], data: Path | None, batch_size: int) -> dict[str, Any]:
    final = Final.load(weights)
    results: dict[str, Any] = {}
    if manuals:
        baseline = Baseline(final.artifact)
        combined_labels: list[str] = []
        combined_old: list[str] = []
        combined_new: list[str] = []
        samples = []
        for path in manuals:
            frame = pd.read_csv(path, dtype=str, keep_default_na=False)
            labels = frame['manual_label'].str.strip().tolist()
            if not labels or any(label not in LABELS for label in labels):
                raise ValueError(f'Invalid manual labels: {path.name}')
            pairs = list(zip(frame['brand'], frame['text'], strict=True))
            old = [r['status'] for r in baseline.predict_many(pairs)]
            new = [r['status'] for r in final.predict_many(pairs)]
            samples.append({'sample': path.name, 'v1': metrics(labels, old), 'v3_c': metrics(labels, new)})
            combined_labels.extend(labels)
            combined_old.extend(old)
            combined_new.extend(new)
        results['manual'] = {'samples': samples, 'combined_v1': metrics(combined_labels, combined_old),
                             'combined_v3_c': metrics(combined_labels, combined_new)}
    if data is not None:
        counts: Counter[str] = Counter()
        for frame in pd.read_csv(data, usecols=['brand', 'text'], dtype=str,
                                 keep_default_na=False, chunksize=batch_size):
            pairs = list(zip(frame['brand'], frame['text'], strict=True))
            counts.update(r['status'] for r in final.predict_many(pairs))
        results['full_scan'] = {'n': sum(counts.values()), 'status_counts': dict(counts)}
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--weights', type=Path, required=True)
    parser.add_argument('--manual', type=Path, action='append', default=[])
    parser.add_argument('--data', type=Path)
    parser.add_argument('--batch-size', type=int, default=2000)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.manual and not args.data:
        parser.error('Supply --manual or --data')
    if args.batch_size <= 0:
        parser.error('Batch size must be positive')
    if args.output.exists():
        raise FileExistsError('Refusing to overwrite existing results')
    result = evaluate(args.weights, args.manual, args.data, args.batch_size)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
