"""Unicode helpers shared by text checks."""

from bisect import bisect_right
from functools import cache
from importlib.resources import files

# Extended_Pictographic, but common in brand names: (c), (r) and TM
BRAND_SIGNS = frozenset({0x00A9, 0x00AE, 0x2122})


def is_emoji(code_point: int) -> bool:
    """Extended_Pictographic code points (as Cogniflex used through ICU), except the brand signs."""

    if code_point in BRAND_SIGNS:
        return False
    starts, ends = _pictographic_ranges()
    index = bisect_right(starts, code_point) - 1
    return index >= 0 and code_point <= ends[index]


@cache
def _pictographic_ranges() -> tuple[tuple[int, ...], tuple[int, ...]]:
    data = files("carat_algorithms.text.ai_leakage").joinpath("data", "extended_pictographic.txt")
    text = data.read_text(encoding="utf-8")
    starts: list[int] = []
    ends: list[int] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        first, _, last = line.partition("..")
        starts.append(int(first, 16))
        ends.append(int(last or first, 16))
    return tuple(starts), tuple(ends)
