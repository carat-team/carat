from carat_algorithms.core import CheckResult, CheckStatus, ProductCard
from carat_algorithms.text.hidden_characters.scanner import CYRILLIC, GREEK, LATIN, Finding, FindingKind, scan

SEVERITY = tuple(FindingKind)

STATUS = {
    FindingKind.PAYLOAD: CheckStatus.WARNING,
    FindingKind.INVISIBLE: CheckStatus.WARNING,
    FindingKind.HOMOGLYPH: CheckStatus.WARNING,
    FindingKind.MIXED_SCRIPT: CheckStatus.REVIEW,
}

SCRIPT_INSTRUMENTAL = {LATIN: "латиницей", CYRILLIC: "кириллицей", GREEK: "греческими буквами"}
SCRIPT_GENITIVE = {LATIN: "латиницы", CYRILLIC: "кириллицы", GREEK: "греческого алфавита"}
SCRIPT_ACCUSATIVE = {LATIN: "латиницу", CYRILLIC: "кириллицу", GREEK: "греческий алфавит"}


class HiddenCharactersCheck:
    """Invisible characters, hidden payloads and lookalike letters in the card's text fields."""

    check_id = "hidden_characters"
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

        findings = [(field, label, finding) for field, label, text in texts for finding in scan(text)]
        if not findings:
            checked = tuple(field for field, _, _ in texts)
            return self._result(CheckStatus.PASS, "OK", "Невидимых символов и букв из другого алфавита нет", checked)

        _, top_label, top = min(findings, key=lambda item: SEVERITY.index(item[2].kind))
        status = STATUS[top.kind]
        field_refs = tuple(dict.fromkeys(field for field, _, finding in findings if STATUS[finding.kind] == status))
        explanation = _describe(top_label, top)
        if len(findings) > 1:
            explanation += f" (всего находок: {len(findings)})"
        return self._result(status, top.kind.value, explanation, field_refs)

    def _result(self, status: CheckStatus, reason: str, explanation: str, field_refs: tuple[str, ...]) -> CheckResult:
        return CheckResult(
            check_id=self.check_id,
            status=status,
            reason_code=f"HIDDEN_CHARACTERS_{reason}",
            explanation=explanation,
            field_refs=field_refs,
            algorithm_version=self.algorithm_version,
        )


def _describe(label: str, finding: Finding) -> str:
    match finding.kind:
        case FindingKind.PAYLOAD:
            preview = f': "{finding.preview}"' if finding.preview else ""
            return f"В {label} скрытая вставка из невидимых символов ({finding.count} шт.){preview}"
        case FindingKind.INVISIBLE:
            return f"В {label} невидимые символы ({finding.count} шт.): {', '.join(finding.code_points)}"
        case FindingKind.HOMOGLYPH:
            others = " и ".join(SCRIPT_GENITIVE[script] for script in finding.other_scripts)
            return (
                f'В {label} слово "{finding.word}" написано {SCRIPT_INSTRUMENTAL[finding.main_script]}, '
                f'но содержит буквы {others}: "{finding.other_letters}"'
            )
        case FindingKind.MIXED_SCRIPT:
            scripts = (finding.main_script, *finding.other_scripts)
            mixed = " и ".join(SCRIPT_ACCUSATIVE[script] for script in scripts)
            return f'В {label} слово "{finding.word}" смешивает {mixed}, возможно, пропущен пробел'
