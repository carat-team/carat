"""Trained ML detector for Carat task #28. No dataset or notebook at inference."""
from __future__ import annotations
from typing import Any
from pathlib import Path
import re
import unicodedata
import numpy as np
import joblib

def normalize(value: object) -> str:
    if not isinstance(value, str):
        return ''
    return re.sub('[\\W_]+', ' ', unicodedata.normalize('NFKC', value).casefold().replace('ё', 'е')).strip()
ALIASES = {'byredo parfums': 'byredo', 'francis kurkdjian': 'maison francis kurkdjian', 'parfum francis kurkdjian': 'maison francis kurkdjian', 'dior': 'christian dior', 'armani': 'giorgio armani', 'd g': 'dolce gabbana', 'ysl': 'yves saint laurent'}
NO_BRAND = {'нет', 'не указан', 'не указано', 'отсутствует', 'отсутствие', 'без бренда', 'нет бренда', 'без знака', 'без товарного знака', 'безтоварного знака', 'бренд отсутствует', 'товарный знак отсутствует', 'без товарной марки', 'no brand', 'no trademark', 'not specified', 'nan', 'none', 'n a'}
SUSPECT = {'aroma', 'честный знак', 'одеколон', 'духи', 'парфюм', 'парфюмерная вода', 'туалетная вода', 'женская', 'мужская', 'женские', 'мужские', 'унисекс', 'tester', 'тестер'}

def canonical(value: object) -> str:
    value = normalize(value)
    return ALIASES.get(value, value)

def valid_brand(brand: str) -> bool:
    return bool(brand and brand not in NO_BRAND and (brand not in SUSPECT) and (not brand.isdigit()) and (not re.match('^(ооо|ао|зао|ип|оао)\\b', brand)))

def pair_features(x: Any, ids: Any, candidate_matrix: Any, scores: Any) -> np.ndarray:
    """Features for a binary logistic classifier; -1 denotes an unknown candidate."""
    row = np.arange(len(ids))
    known = ids >= 0
    safe = np.maximum(ids, 0)
    own = np.where(known, scores[row, safe], 0.0)
    other = scores.copy()
    other[row[known], safe[known]] = -np.inf
    strongest = other.max(axis=1)
    best = scores.max(axis=1)
    second = np.partition(scores, -2, axis=1)[:, -2]
    lexical = np.asarray(x.multiply(candidate_matrix).sum(axis=1)).ravel()
    return np.column_stack([own, strongest, own - strongest, best, best - second, lexical]).astype(np.float32)

class TrademarkMLDetector:

    def __init__(self, artifact: dict[str, Any]) -> None:
        if artifact.get('schema_version') != 2:
            raise ValueError('Unsupported trademark model schema')
        self.artifact = artifact
        self.brands = [str(b) for b in artifact['brands']]
        self.index = {b: i for i, b in enumerate(self.brands)}

    @classmethod
    def load(cls, path: str | Path) -> TrademarkMLDetector:
        return cls(joblib.load(path))

    def predict_many(self, pairs: Any) -> list[dict[str, Any]]:
        out = []
        eligible = []
        titles = []
        candidates = []
        ids = []
        a = self.artifact
        for i, (brand, text) in enumerate(pairs):
            b, t = (canonical(brand), normalize(text))
            result = dict(status='REVIEW', method='ml_trademark', declared_brand=brand, p_match=None, confidence=None, detected_brands=[], reason='')
            out.append(result)
            if not t or len(t) > 500 or (not b) or (not valid_brand(b) and b not in NO_BRAND):
                result['reason'] = 'Недостаточные или некорректные входные данные'
            else:
                eligible.append(i)
                titles.append(t)
                candidates.append(b)
                ids.append(self.index.get(b, -1))
        if not eligible:
            return out
        x = a['vectorizer'].transform(titles)
        scores = a['brand_classifier'].predict_proba(x)
        ids = np.asarray(ids, dtype=int)
        cand = a['vectorizer'].transform(candidates)
        f = pair_features(x, ids, cand, scores)
        p = a['classifier'].predict_proba(f)[:, 1]
        for j, i in enumerate(eligible):
            r = out[i]
            score = float(p[j])
            top = int(scores[j].argmax())
            strength = float(f[j, 3])
            margin = float(f[j, 4])
            r['p_match'] = score
            r['detected_brands'] = [self.brands[top]] if strength >= a['min_evidence'] else []
            if strength < a['min_evidence'] or margin < a['min_margin']:
                r['reason'] = 'Недостаточно уверенное распознавание бренда моделью'
            elif ids[j] < 0:
                if score <= a['mismatch_threshold'] and strength >= a['unknown_min_evidence'] and (margin >= a['unknown_min_margin']) and (float(f[j, 5]) < a['unknown_max_lexical']):
                    r.update(status='MISMATCH', confidence=1 - score, reason='ML-модель уверенно распознала другой известный бренд; требуется учитывать возможные алиасы/аналоги')
                else:
                    r['reason'] = 'Неизвестный или отсутствующий товарный знак; недостаточно доказательств конфликта'
            elif score >= a['match_threshold']:
                r.update(status='MATCH', confidence=score, reason='ML-модель прогнозирует соответствие')
            elif score <= a['mismatch_threshold']:
                r.update(status='MISMATCH', confidence=1 - score, reason='ML-модель прогнозирует несоответствие')
            else:
                r['reason'] = 'Оценка модели находится в зоне неопределённости'
        return out

    def check_trademark(self, brand: str, text: str) -> dict[str, Any]:
        return self.predict_many([(brand, text)])[0]
