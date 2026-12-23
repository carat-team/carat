# Hidden characters check

Ported from Cogniflex (Taiga #108). Covers T5-T7. Reads `fullName` and `brand`; needs no extras or weights.

| Status | Reason code | When |
|---|---|---|
| WARNING | `HIDDEN_CHARACTERS_PAYLOAD` | Tag characters, 2+ variation selectors or 4+ zero-width characters in a row |
| WARNING | `HIDDEN_CHARACTERS_INVISIBLE` | Zero-width characters, soft hyphen, BOM, bidi controls, control characters |
| WARNING | `HIDDEN_CHARACTERS_HOMOGLYPH` | A word mixes alphabets with lookalike letters (`Chаnel` with a Cyrillic `а`) |
| REVIEW | `HIDDEN_CHARACTERS_MIXED_SCRIPT` | A word mixes alphabets with letters that do not look alike (`EDPдухи`) |
