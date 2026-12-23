# AI leakage check

Ported from Cogniflex (Taiga #108). Covers T1-T4, T13 and T14. Reads `fullName` and `brand`; needs no extras or weights.

The `ai_leakage` patterns are in `text/ai_leakage/data/*.txt`, one regular expression per line.

| Status | Reason code | When |
|---|---|---|
| WARNING | `AI_LEAKAGE_ASSISTANT_PHRASE` | "как языковая модель", "as an AI language model" |
| WARNING | `AI_LEAKAGE_SCAFFOLD` | "Конечно!", "Вот несколько вариантов", "Надеюсь, это поможет" |
| WARNING | `AI_LEAKAGE_PLACEHOLDER` | `[Название бренда]`, `{brand}`, `XX мл`, lorem ipsum |
| REVIEW | `AI_LEAKAGE_FORMATTING` | Markdown or emoji (`Extended_Pictographic` without the (c), (r) and TM signs) |
