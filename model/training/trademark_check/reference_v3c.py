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
ALIASES = {'byredo parfums': 'byredo', 'francis kurkdjian': 'maison francis kurkdjian', 'parfum francis kurkdjian': 'maison francis kurkdjian', 'dior': 'christian dior', 'armani': 'giorgio armani', 'd g': 'dolce gabbana', 'ysl': 'yves saint laurent', 'hfc': 'haute fragrance company', 'mfk': 'maison francis kurkdjian'}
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

    def _predict_many_v2(self, pairs: Any) -> list[dict[str, Any]]:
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
            if not t or len(t) > 500:
                result['reason'] = 'Недостаточные или некорректные входные данные'
            elif not b or b in NO_BRAND or b in {'нет знака', 'нет товарного знака', 'unbranded'}:
                result['reason'] = 'Товарный знак отсутствует; требуется отдельная проверка'
            elif not valid_brand(b):
                result['reason'] = 'Недостаточные или некорректные входные данные'
            elif t in {'парфюмерные средства', 'парфюмерная продукция', 'продукция парфюмерная', 'парфюмерная вода', 'туалетная вода', 'духи', 'одеколон', 'perfume', 'fragrance', 'eau de parfum', 'eau de toilette'} or (len(t.split()) == 1 and b.startswith(t + ' ')):
                result['reason'] = 'Недостаточно информативное наименование; требуется ручная проверка'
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
                r['reason'] = 'Товарный знак неизвестен модели; требуется ручная проверка'
            elif score >= a['match_threshold']:
                r.update(status='MATCH', confidence=score, reason='ML-модель прогнозирует соответствие')
            elif score <= a['mismatch_threshold']:
                r.update(status='MISMATCH', confidence=1 - score, reason='ML-модель прогнозирует несоответствие')
            else:
                r['reason'] = 'Оценка модели находится в зоне неопределённости'
        return out

    def predict_many(self, pairs: Any) -> list[dict[str, Any]]:
        """Итоговый прототип ML v3-C."""
        import numpy as np
        import unicodedata
        pairs = list(pairs)
        results = self._predict_many_v2(pairs)
        if not pairs:
            return results
        a = self.artifact

        def search_normalize(value: object) -> str:
            value = normalize(value)
            output = []
            for char in value:
                if unicodedata.name(char, '').startswith('LATIN'):
                    output.append(''.join((symbol for symbol in unicodedata.normalize('NFD', char) if not unicodedata.combining(symbol))))
                else:
                    output.append(char)
            return ''.join(output)

        def mentioned(brand: str, title: str) -> bool:
            canonical_brand = canonical(brand)
            if not canonical_brand:
                return False
            variants = {search_normalize(brand), search_normalize(canonical_brand)}
            for alias, target in ALIASES.items():
                if target == canonical_brand:
                    variants.add(search_normalize(alias))
            title = ' ' + search_normalize(title) + ' '
            return any((' ' + variant + ' ' in title for variant in variants if variant))
        generic_titles = {'парфюмерные средства', 'парфюмерная продукция', 'продукция парфюмерная', 'парфюмерная вода', 'туалетная вода', 'духи', 'одеколон', 'perfume', 'fragrance', 'eau de parfum', 'eau de toilette'}
        eligible = []
        for i, result in enumerate(results):
            reason = result.get('reason', '')
            if result['status'] == 'MISMATCH' or reason.startswith('Товарный знак отсутствует') or reason.startswith('Товарный знак неизвестен модели'):
                eligible.append(i)
        if not eligible:
            return results
        titles = [normalize(pairs[i][1]) for i in eligible]
        brands = [canonical(pairs[i][0]) for i in eligible]
        ids = np.asarray([self.index.get(brand, -1) for brand in brands], dtype=int)
        x = a['vectorizer'].transform(titles)
        candidate_matrix = a['vectorizer'].transform(brands)
        scores = a['brand_classifier'].predict_proba(x)
        features = pair_features(x, ids, candidate_matrix, scores)
        probabilities = a['classifier'].predict_proba(features)[:, 1]
        top_indices = scores.argmax(axis=1)
        for j, i in enumerate(eligible):
            result = results[i]
            brand, title = pairs[i]
            reason = result.get('reason', '')
            candidate = self.brands[top_indices[j]]
            probability = float(probabilities[j])
            strength = float(features[j, 3])
            margin = float(features[j, 4])
            lexical = float(features[j, 5])
            direct_conflict = mentioned(candidate, title) and (not mentioned(brand, title)) and (search_normalize(canonical(candidate)) != search_normalize(canonical(brand)))
            strong_evidence = probability <= a['mismatch_threshold'] and strength >= a['unknown_min_evidence'] and (margin >= a['unknown_min_margin']) and (lexical < a['unknown_max_lexical'])
            confirmed_evidence = direct_conflict and strong_evidence
            if result['status'] == 'MISMATCH' and (not direct_conflict):
                result.update(status='REVIEW', confidence=None, reason='Предполагаемый конфликт ML не подтвержден наименованием')
            unknown_brand = reason.startswith('Товарный знак неизвестен модели')
            missing_brand = reason.startswith('Товарный знак отсутствует')
            informative = normalize(title) not in generic_titles
            if confirmed_evidence and (unknown_brand or (missing_brand and informative and bool(canonical(brand)))):
                result.update(status='MISMATCH', p_match=probability, confidence=1 - probability, detected_brands=[candidate], reason='Предполагаемое несоответствие ML поддерживается текстовым совпадением')
        return results

    def check_trademark(self, brand: str, text: str) -> dict[str, Any]:
        return self.predict_many([(brand, text)])[0]
