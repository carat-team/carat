"""Find invisible characters, hidden payloads and words that mix alphabets.

Ported from the Cogniflex static text rules T5 (zero-width characters), T6 (steganography) and T7 (confusable
script).
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from carat_algorithms.text.unicode import is_emoji

ZERO_WIDTH = frozenset({0x00AD, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF})
BIDI_CONTROLS = frozenset({0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)})
TAGS = range(0xE0000, 0xE0080)
VARIATION_SELECTORS = frozenset({*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)})
ALLOWED_CONTROLS = frozenset({0x09, 0x0A, 0x0D})
ZERO_WIDTH_JOINER = 0x200D

MIN_SELECTOR_RUN = 2
MIN_ZERO_WIDTH_RUN = 4
MAX_PAYLOAD_PREVIEW = 40
MAX_LISTED_CODE_POINTS = 3

LATIN = "LATIN"
CYRILLIC = "CYRILLIC"
GREEK = "GREEK"
SCRIPTS = (LATIN, CYRILLIC, GREEK)

# Letters that look like a letter of another alphabet in common fonts
LOOKALIKES = {
    LATIN: frozenset("aceijopsxyABCEHIJKMOPSTXY"),
    CYRILLIC: frozenset("аеорсухіјѕԁӏАВЕКМНОРСТУХІЈЅ"),
    GREEK: frozenset("ικνορτυχΑΒΕΖΗΙΚΜΝΟΡΤΥΧ"),
}

WORD = re.compile(r"[^\W\d_]+")


class FindingKind(StrEnum):
    """Kinds of findings, most severe first."""

    PAYLOAD = "PAYLOAD"
    INVISIBLE = "INVISIBLE"
    HOMOGLYPH = "HOMOGLYPH"
    MIXED_SCRIPT = "MIXED_SCRIPT"


@dataclass(frozen=True)
class Finding:
    kind: FindingKind
    count: int = 0
    code_points: tuple[str, ...] = ()
    preview: str = ""
    word: str = ""
    main_script: str = ""
    other_scripts: tuple[str, ...] = ()
    other_letters: str = ""


def scan(text: str) -> list[Finding]:
    text = unicodedata.normalize("NFC", text)
    findings = _hidden_findings(text)
    findings.extend(_script_findings(text))
    return findings


def _hidden_findings(text: str) -> list[Finding]:
    code_points = [ord(char) for char in text]
    findings: list[Finding] = []
    in_payload: set[int] = set()

    tag_positions = [index for index, code_point in enumerate(code_points) if code_point in TAGS]
    if tag_positions:
        in_payload.update(tag_positions)
        findings.append(_payload(len(tag_positions), _decode_tags([code_points[i] for i in tag_positions])))

    for run in _runs(code_points, lambda code_point: code_point in VARIATION_SELECTORS):
        if len(run) >= MIN_SELECTOR_RUN:
            in_payload.update(run)
            findings.append(_payload(len(run), _decode_selectors([code_points[i] for i in run])))

    for run in _runs(code_points, lambda code_point: code_point in ZERO_WIDTH):
        if len(run) >= MIN_ZERO_WIDTH_RUN:
            in_payload.update(run)
            findings.append(_payload(len(run), ""))

    invisible = [
        index for index in range(len(code_points)) if index not in in_payload and _is_invisible(code_points, index)
    ]
    if invisible:
        listed = tuple(dict.fromkeys(f"U+{code_points[index]:04X}" for index in invisible))
        findings.append(
            Finding(kind=FindingKind.INVISIBLE, count=len(invisible), code_points=listed[:MAX_LISTED_CODE_POINTS])
        )
    return findings


def _is_invisible(code_points: list[int], index: int) -> bool:
    code_point = code_points[index]
    if code_point == ZERO_WIDTH_JOINER and _joins_emoji(code_points, index):
        return False
    if code_point in ZERO_WIDTH or code_point in BIDI_CONTROLS:
        return True
    return unicodedata.category(chr(code_point)) == "Cc" and code_point not in ALLOWED_CONTROLS


def _joins_emoji(code_points: list[int], index: int) -> bool:
    if index == 0 or index == len(code_points) - 1:
        return False
    before = code_points[index - 1]
    if before in VARIATION_SELECTORS and index >= 2:
        before = code_points[index - 2]
    return is_emoji(before) and is_emoji(code_points[index + 1])


def _runs(code_points: list[int], belongs: Callable[[int], bool]) -> list[list[int]]:
    runs: list[list[int]] = []
    current: list[int] = []
    for index, code_point in enumerate(code_points):
        if belongs(code_point):
            current.append(index)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def _payload(count: int, preview: str) -> Finding:
    return Finding(kind=FindingKind.PAYLOAD, count=count, preview=preview)


def _decode_tags(code_points: list[int]) -> str:
    decoded = "".join(chr(code_point - TAGS.start) for code_point in code_points)
    return _printable(decoded)


def _decode_selectors(code_points: list[int]) -> str:
    data = bytes(
        code_point - 0xFE00 if code_point <= 0xFE0F else code_point - 0xE0100 + 16 for code_point in code_points
    )
    return _printable(data.decode("utf-8", errors="ignore"))


def _printable(text: str) -> str:
    return "".join(char for char in text if char.isprintable())[:MAX_PAYLOAD_PREVIEW]


def _script_findings(text: str) -> list[Finding]:
    findings: list[Finding] = []
    for match in WORD.finditer(text):
        word = match.group()
        scripts = Counter(script for script in map(_script, word) if script is not None)
        if LATIN not in scripts or (CYRILLIC not in scripts and GREEK not in scripts):
            continue

        main_script = scripts.most_common(1)[0][0]
        other_letters = "".join(char for char in word if _script(char) not in (main_script, None))
        other_scripts = tuple(script for script in SCRIPTS if script in scripts and script != main_script)
        homoglyphs = all(char in LOOKALIKES[_script(char) or main_script] for char in other_letters)
        findings.append(
            Finding(
                kind=FindingKind.HOMOGLYPH if homoglyphs else FindingKind.MIXED_SCRIPT,
                word=word,
                main_script=main_script,
                other_scripts=other_scripts,
                other_letters="".join(dict.fromkeys(other_letters)),
            )
        )
    return findings


def _script(char: str) -> str | None:
    name = unicodedata.name(char, "")
    for script in SCRIPTS:
        if name.startswith(script):
            return script
    return None
