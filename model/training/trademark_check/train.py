"""Train a supervised trademark ML prototype with weak labels and synthetic negatives."""
from __future__ import annotations
from typing import Any
import argparse
import json
from pathlib import Path
import time
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from reference_v1 import normalize, canonical, valid_brand, pair_features, TrademarkMLDetector
SEED = 42

def report(y: Any, pred: Any) -> dict[str, Any]:
    y = np.asarray(y)
    pred = np.asarray(pred)
    decided = pred != 'REVIEW'
    return {'n': len(y), 'decided': int(decided.sum()), 'coverage': float(decided.mean()), 'accuracy_decided': float((y[decided] == pred[decided]).mean()) if decided.any() else None, 'matrix': pd.crosstab(pd.Series(y, name='actual'), pd.Series(pred, name='predicted')).reindex(index=['MATCH', 'MISMATCH'], columns=['MATCH', 'MISMATCH', 'REVIEW'], fill_value=0).to_dict(orient='index'), 'metrics': classification_report(y, pred, labels=['MATCH', 'MISMATCH'], output_dict=True, zero_division=0)}

def make_pairs(frame: pd.DataFrame, a: dict[str, Any], rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    ix = {b: i for i, b in enumerate(a['brands'])}
    ids = frame.brand.map(ix).to_numpy(dtype=int)
    x = a['vectorizer'].transform(frame.text)
    scores = a['brand_classifier'].predict_proba(x)
    other = scores.copy()
    other[np.arange(len(ids)), ids] = -np.inf
    hard = other.argmax(axis=1)
    random = rng.integers(0, len(ix) - 1, len(ids))
    random += random >= ids
    negative = np.where(rng.random(len(ids)) < 0.5, hard, random)
    neg_brands = np.array(a['brands'], dtype=object)[negative]
    absent = rng.random(len(ids)) < 0.25
    negative[absent] = -1
    neg_brands[absent] = rng.choice(['без бренда', 'нет', 'не указан', 'без товарного знака', 'other unknown trademark'], absent.sum())
    pos = pair_features(x, ids, a['vectorizer'].transform(frame.brand), scores)
    neg = pair_features(x, negative, a['vectorizer'].transform(neg_brands), scores)
    pairs = pd.DataFrame({'brand': list(frame.brand) + list(neg_brands), 'text': list(frame.text) * 2})
    y = np.r_[np.ones(len(ids), dtype=int), np.zeros(len(ids), dtype=int)]
    return (np.vstack([pos, neg]), y, pairs)

def train(data_path: str | Path, output_path: str | Path, manual_path: str | Path | None=None, per_brand_cap: int=400, min_brand_examples: int=60) -> dict[str, Any]:
    start = time.perf_counter()
    rng = np.random.default_rng(SEED)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = pd.read_csv(data_path, usecols=['brand', 'text', 'brand_in_text'], dtype=str)
    total = len(data)
    data = data.dropna().copy()
    data['brand'] = data.brand.map(canonical)
    data['term'] = data.brand_in_text.map(canonical)
    data['text'] = data.text.map(normalize)
    data = data[data.brand.map(valid_brand) & data.term.ne('') & data.text.str.len().between(8, 500)][['brand', 'term', 'text']].drop_duplicates()
    manual = None
    if manual_path is not None:
        manual = pd.read_csv(manual_path, dtype=str).fillna('')
        data = data[~data.text.isin(set(manual.text.map(normalize)))].copy()
    data['fold'] = (pd.util.hash_pandas_object(data.text, index=False) % 10).astype(int)
    source = data[data.fold < 6]
    exact = source[source.brand.eq(source.term)]
    exact_counts = exact[['brand', 'text']].drop_duplicates().brand.value_counts()
    known = set(exact_counts[exact_counts >= min_brand_examples].index)
    freq = source[['term', 'brand', 'text']].drop_duplicates().groupby(['term', 'brand']).size().rename('n').reset_index()
    freq['total'] = freq.groupby('term').n.transform('sum')
    freq['share'] = freq.n / freq.total
    assoc = freq[(freq.n >= 8) & (freq.share >= 0.8) & freq.brand.isin(known) & ~freq.term.isin(known) & freq.term.map(valid_brand) & freq.term.str.len().ge(4)]
    mapping = dict(zip(assoc.term, assoc.brand))
    supported = data.brand.eq(data.term) | data.term.map(mapping).eq(data.brand)
    weak = data[supported & data.brand.isin(known)][['brand', 'text', 'fold']].drop_duplicates()
    weak = weak[~weak.text.duplicated(keep=False)].copy()
    profiles = weak[weak.fold < 6].sample(frac=1, random_state=SEED).groupby('brand', group_keys=False).head(per_brand_cap)
    brands = sorted(profiles.brand.unique())
    fit = weak[weak.fold.between(6, 7) & weak.brand.isin(brands)].sample(frac=1, random_state=SEED).groupby('brand', group_keys=False).head(max(100, per_brand_cap // 3))
    test = weak[weak.fold.ge(8) & weak.brand.isin(brands)].sample(frac=1, random_state=SEED).groupby('brand', group_keys=False).head(max(100, per_brand_cap // 3))
    if len(brands) < 3 or not len(fit) or (not len(test)):
        raise ValueError('Недостаточно данных для обучения и теста')
    assert not (set(profiles.text) & set(fit.text) or set(profiles.text) & set(test.text) or set(fit.text) & set(test.text))
    print(f'Исходный CSV: {total:,}; брендов: {len(brands)}; обучающих ассоциаций: {len(mapping)}', flush=True)
    print('Профили / обучение бинарной модели / тест:', len(profiles), len(fit), len(test), flush=True)
    vectorizer = TfidfVectorizer(analyzer='char', ngram_range=(2, 5), min_df=2, max_features=40000, dtype=np.float32, sublinear_tf=True)
    x = vectorizer.fit_transform(profiles.text)
    brand_clf = MultinomialNB(alpha=0.015)
    brand_clf.fit(x, profiles.brand)
    a = {'schema_version': 2, 'brands': list(brand_clf.classes_), 'vectorizer': vectorizer, 'brand_classifier': brand_clf, 'match_threshold': 0.8, 'mismatch_threshold': 0.2, 'min_evidence': 0.25, 'min_margin': 0.1, 'unknown_min_evidence': 0.65, 'unknown_min_margin': 0.35, 'unknown_max_lexical': 0.25}
    X, y, _ = make_pairs(fit, a, rng)
    clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=300, random_state=SEED))
    clf.fit(X, y)
    a['classifier'] = clf
    Xt, yt, pairs = make_pairs(test, a, rng)
    p = clf.predict_proba(Xt)[:, 1]
    actual = np.where(yt == 1, 'MATCH', 'MISMATCH')
    forced = np.where(p >= 0.5, 'MATCH', 'MISMATCH')
    detector = TrademarkMLDetector(a)
    pred = []
    for i in range(0, len(pairs), 2000):
        part = pairs.iloc[i:i + 2000]
        pred.extend((r['status'] for r in detector.predict_many(zip(part.brand, part.text))))
    metrics = {'source_rows': total, 'weak_unique_titles': len(weak), 'weak_associations': len(mapping), 'brands': len(brands), 'profile_titles': len(profiles), 'train_pairs': len(y), 'synthetic_test_pairs': len(yt), 'synthetic_forced': report(actual, forced), 'synthetic_selective': report(actual, pred)}
    if manual is not None:
        res = detector.predict_many(zip(manual.brand, manual.text))
        manual = manual.assign(predicted_status=[r['status'] for r in res], p_match=[r['p_match'] for r in res], reason=[r['reason'] for r in res])
        known_mask = manual.manual_label.isin(['MATCH', 'MISMATCH'])
        metrics['manual'] = report(manual.loc[known_mask, 'manual_label'], manual.loc[known_mask, 'predicted_status'])
        metrics['manual_uncertain_predictions'] = manual.loc[~known_mask, 'predicted_status'].value_counts().to_dict()
        metrics['manual_all_coverage'] = float(manual.predicted_status.ne('REVIEW').mean())
        manual.to_csv(output_path.parent / 'manual_predictions.csv', index=False, encoding='utf-8-sig')
    joblib.dump(a, output_path, compress=3)
    metrics['elapsed_seconds'] = round(time.perf_counter() - start, 2)
    output_path.with_suffix('.metrics.json').write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(metrics, ensure_ascii=False, indent=2), flush=True)
    return metrics
if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--data', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--manual')
    p.add_argument('--per-brand-cap', type=int, default=400)
    args = p.parse_args()
    train(args.data, args.output, args.manual, args.per_brand_cap)
