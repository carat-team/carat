"""Phrases, template gaps and markup that a chat-bot answer leaves in a card field.

Ported from the Cogniflex static text rules T1 (direct leakage), T2 (conversational scaffold), T3 (knowledge
cutoff), T4 (placeholders), T13 (Markdown) and T14 (emoji). The patterns live in data/*.txt, one per line.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from importlib.resources import files

from carat_algorithms.text.unicode import is_emoji

MAX_FRAGMENT = 60

# Curly quotes, guillemets and dashes fold to ASCII, "ё" to "е"
QUOTES = str.maketrans(
    "\u2018\u2019\u201a\u201b\u02bc\u201c\u201d\u201e\u00ab\u00bb\u2010\u2011\u2012\u2013\u2014\u2015\u0451",
    "'''''\"\"\"\"\"------\u0435",
)
SPACES = re.compile(r"[^\S\n]+")


class LeakageKind(StrEnum):
    """Kinds of findings, most severe first."""

    ASSISTANT_PHRASE = "ASSISTANT_PHRASE"
    SCAFFOLD = "SCAFFOLD"
    PLACEHOLDER = "PLACEHOLDER"
    FORMATTING = "FORMATTING"


@dataclass(frozen=True)
class Leakage:
    kind: LeakageKind
    fragment: str


PATTERN_FILES = {
    LeakageKind.ASSISTANT_PHRASE: "assistant_phrases.txt",
    LeakageKind.SCAFFOLD: "scaffolds.txt",
    LeakageKind.PLACEHOLDER: "placeholders.txt",
    LeakageKind.FORMATTING: "markup.txt",
}


@cache
def patterns(kind: LeakageKind) -> tuple[re.Pattern[str], ...]:
    text = files("carat_algorithms.text.ai_leakage").joinpath("data", PATTERN_FILES[kind]).read_text(encoding="utf-8")
    return tuple(re.compile(line) for line in text.splitlines() if line.strip() and not line.startswith("#"))


def find_leakage(text: str) -> list[Leakage]:
    """Return at most one finding per kind: the first pattern of the group that matches."""

    surface = normalize(text)
    found: list[Leakage] = []
    for kind in LeakageKind:
        match = next((match for pattern in patterns(kind) if (match := pattern.search(surface)) is not None), None)
        if match is not None:
            found.append(Leakage(kind=kind, fragment=_fragment(match.group())))

    emoji = "".join(dict.fromkeys(char for char in text if is_emoji(ord(char))))
    if emoji and not any(leakage.kind == LeakageKind.FORMATTING for leakage in found):
        found.append(Leakage(kind=LeakageKind.FORMATTING, fragment=emoji))
    return found


def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).casefold().translate(QUOTES)
    visible = "".join(char for char in folded if unicodedata.category(char) != "Cf")
    return SPACES.sub(" ", visible).strip()


def _fragment(match: str) -> str:
    fragment = match.strip()
    return fragment if len(fragment) <= MAX_FRAGMENT else fragment[: MAX_FRAGMENT - 3] + "..."
