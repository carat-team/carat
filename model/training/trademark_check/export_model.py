"""Export trusted ML v3-C parameters and reference decisions, without retraining."""

import argparse
import base64
import csv
import hashlib
import importlib.util
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def export_parameters(artifact: dict, output: Path) -> None:
    if artifact['schema_version'] != 2:
        raise ValueError('Unsupported original schema')
    vectorizer = artifact['vectorizer']
    nb = artifact['brand_classifier']
    pipeline = artifact['classifier']
    if not isinstance(vectorizer, TfidfVectorizer) or not isinstance(nb, MultinomialNB):
        raise ValueError('Unexpected vectorizer or classifier')
    if not isinstance(pipeline, Pipeline) or len(pipeline.steps) != 2:
        raise ValueError('Unexpected binary pipeline')
    scaler, lr = (step for _, step in pipeline.steps)
    if not isinstance(scaler, StandardScaler) or not isinstance(lr, LogisticRegression):
        raise ValueError('Unexpected binary pipeline')
    if not (vectorizer.analyzer == 'char' and vectorizer.ngram_range == (2, 5)
            and vectorizer.sublinear_tf and vectorizer.use_idf and vectorizer.norm == 'l2'
            and vectorizer.lowercase and vectorizer.strip_accents is None
            and vectorizer.preprocessor is None and vectorizer.dtype == np.float32
            and not vectorizer.binary and scaler.with_mean and scaler.with_std
            and list(lr.classes_) == [0, 1] and list(nb.classes_) == list(artifact['brands'])):
        raise ValueError('Unexpected model configuration; do not export')
    threshold_names = ('match_threshold', 'mismatch_threshold', 'min_evidence', 'min_margin',
                       'unknown_min_evidence', 'unknown_min_margin', 'unknown_max_lexical')
    data = {
        'format_version': 1,
        'strategy': 'trademark_v3_c',
        'brands': [str(brand) for brand in artifact['brands']],
        'vocabulary': {key: int(value) for key, value in vectorizer.vocabulary_.items()},
        'idf': vectorizer.idf_.tolist(),
        'log_prob_f64le': base64.b64encode(np.asarray(nb.feature_log_prob_, dtype='<f8').tobytes()).decode('ascii'),
        'priors': nb.class_log_prior_.tolist(),
        'means': scaler.mean_.tolist(),
        'scales': scaler.scale_.tolist(),
        'coefficients': lr.coef_[0].tolist(),
        'intercept': float(lr.intercept_[0]),
        'thresholds': {key: float(artifact[key]) for key in threshold_names},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as file:
        json.dump(data, file, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--weights', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True, help='Original trusted trademark_ml.py')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--manual', type=Path, action='append', required=True)
    parser.add_argument('--decisions', type=Path, required=True, help='Local private parity fixture; never commit')
    args = parser.parse_args()
    if args.output.exists() or args.decisions.exists():
        raise FileExistsError('Refusing to overwrite existing output')
    # Only use the artifact produced by the user in the original environment.
    artifact = joblib.load(args.weights)
    spec = importlib.util.spec_from_file_location('reference_trademark', args.reference)
    if spec is None or spec.loader is None:
        raise ValueError('Reference module unavailable')
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    detector = reference.TrademarkMLDetector(artifact)
    pairs = []
    for path in args.manual:
        with path.open(encoding='utf-8-sig', newline='') as file:
            pairs.extend((row['brand'], row['text']) for row in csv.DictReader(file))
    if len(pairs) != 200:
        raise ValueError(f'Expected 200 reference rows, got {len(pairs)}')
    pairs.extend([('Chanel', 'Chanel Allure Homme'), ('Chanel', 'Gucci Bloom'), ('Byredo', 'Gypsy Water'),
                  ('Byredo', 'Blanche'), ('Prada', 'Парфюмерная вода'), ('', ''),
                  ('Без товарного знака', 'Gucci Bloom'), ('Lancôme', 'LANCOME La Vie Est Belle')])
    predictions = detector.predict_many(pairs)
    records = [{'brand': brand, 'text': title, 'expected': result['status']}
               for (brand, title), result in zip(pairs, predictions, strict=True)]
    export_parameters(artifact, args.output)
    args.decisions.parent.mkdir(parents=True, exist_ok=True)
    with args.decisions.open('x', encoding='utf-8') as file:
        json.dump(records, file, ensure_ascii=False)
    print('Reference decisions:', len(records))
    print('Model SHA256:', hashlib.sha256(args.output.read_bytes()).hexdigest())
    print('Model:', args.output)
    print('Private reference fixture:', args.decisions)


if __name__ == '__main__':
    main()
