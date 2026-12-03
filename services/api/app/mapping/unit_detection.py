"""
Unit detection from column NAME only (Sprint 2 Part 3 directive §7).
Never infers a unit from data values, and never assumes a unit when the
name doesn't declare one -- "Au" alone returns unit=None ("unknown"), it
does NOT default to "ppm" just because that's the common convention.
"""
import re

_UNIT_SUFFIX_PATTERN = re.compile(
    r"^(?P<base>.+?)[\s_]*\(?\s*(?P<unit>ppm|ppb|pct|percent|%)\s*\)?$",
    re.IGNORECASE,
)

_UNIT_CANONICAL = {"ppm": "ppm", "ppb": "ppb", "pct": "pct", "percent": "pct", "%": "pct"}


def detect_unit_and_base(column_name: str) -> tuple[str, str | None]:
    """Returns (base_name_without_unit, unit_or_None). base_name is still
    the original casing/spacing minus the matched unit suffix -- callers
    normalize it separately for alias lookup. Does not touch the source
    dataframe's actual column name in any way; this is a read-only,
    throwaway parse for mapping-suggestion purposes only."""
    match = _UNIT_SUFFIX_PATTERN.match(column_name.strip())
    if not match:
        return column_name, None
    base = match.group("base").strip().rstrip("_- ")
    unit = _UNIT_CANONICAL[match.group("unit").lower()]
    return base, unit
