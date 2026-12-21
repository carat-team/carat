from carat_algorithms.core import CheckResult, CheckStatus, ProductCard
from carat_algorithms.text.ai_leakage.patterns import Leakage, LeakageKind, find_leakage

SEVERITY = tuple(LeakageKind)

STATUS = {
    LeakageKind.ASSISTANT_PHRASE: CheckStatus.WARNING,
    LeakageKind.SCAFFOLD: CheckStatus.WARNING,
    LeakageKind.PLACEHOLDER: CheckStatus.WARNING,
    LeakageKind.FORMATTING: CheckStatus.REVIEW,
}

DESCRIPTION = {
    LeakageKind.ASSISTANT_PHRASE: "фраза из ответа ИИ-ассистента",
    LeakageKind.SCAFFOLD: "служебная фраза из ответа чат-бота",
    LeakageKind.PLACEHOLDER: "незаполненный шаблон",
    LeakageKind.FORMATTING: "разметка или эмодзи",
}


class AiLeakageCheck:
    """Traces of a copied chat-bot answer in the card's text fields."""

    check_id = "ai_leakage"
    algorithm_version = 1

    def run(self, card: ProductCard) -> CheckResult:
        texts = [
            (field, label, text)
            for field, label, text in (("fullName", "наименовании", card.full_name), ("brand", "бренде", card.brand))
            if text is not None
        ]
        if not texts:
            return self._result(
                CheckStatus.NOT_CHECKED, "NO_TEXT", "Наименование и бренд не указаны", ("fullName", "brand")
            )

        findings = [(field, label, leakage) for field, label, text in texts for leakage in find_leakage(text)]
        if not findings:
            checked = tuple(field for field, _, _ in texts)
            return self._result(CheckStatus.PASS, "OK", "Фраз из ответа чат-бота и шаблонов нет", checked)

        _, top_label, top = min(findings, key=lambda item: SEVERITY.index(item[2].kind))
        status = STATUS[top.kind]
        field_refs = tuple(dict.fromkeys(field for field, _, leakage in findings if STATUS[leakage.kind] == status))
        explanation = _describe(top_label, top)
        if len(findings) > 1:
            explanation += f" (всего находок: {len(findings)})"
        return self._result(status, top.kind.value, explanation, field_refs)

    def _result(self, status: CheckStatus, reason: str, explanation: str, field_refs: tuple[str, ...]) -> CheckResult:
        return CheckResult(
            check_id=self.check_id,
            status=status,
            reason_code=f"AI_LEAKAGE_{reason}",
            explanation=explanation,
            field_refs=field_refs,
            algorithm_version=self.algorithm_version,
        )


def _describe(label: str, leakage: Leakage) -> str:
    return f'В {label} {DESCRIPTION[leakage.kind]}: "{leakage.fragment}"'
