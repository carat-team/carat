"""Keep experimental weights only where variable text motivates further ML research."""

RETAINED_MODEL_TASKS = frozenset({"perfumery_type", "volume_vs_name", "brand_consistency"})

MODEL_DECISIONS = {
    "perfumery_type": "Retain as research candidate: synthetic benefit; verify on real ambiguous names",
    "volume_vs_name": "Retain for complex-text research only; no measured advantage over rules on simple volumes",
    "brand_consistency": "Retain for alias/transliteration research; no comparison against an implemented check yet",
    "gtin_format": "Remove: exact mathematical rule; severe real-data false positives",
    "brand_value": "Remove: configured list, normalization and conservative fuzzy matching suffice",
    "field_limits": "Remove: exact supplied schema bounds",
    "tnved_type": "Remove: approved lookup table should define known type/code associations",
    "name_composition": "Remove: poor transfer to new name constructions; keep formal rules",
}
