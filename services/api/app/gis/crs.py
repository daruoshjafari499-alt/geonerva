"""
CRS parsing (Sprint 3 Part 4 directive §10). The single hard rule this
entire Part exists to enforce: never guess a CRS. `crs_declared` on a
canonical_coordinates row (Part 1) is free text a human or source file
supplied -- this module extracts a usable SRID from it ONLY when the text
unambiguously identifies one. Anything else -- blank, "unknown", "local
grid", a typo, a name without a code -- yields None, never a fallback
default (never WGS84, never anything).
"""
from __future__ import annotations

import re

_EPSG_PATTERN = re.compile(r"^\s*EPSG\s*:?\s*(\d+)\s*$", re.IGNORECASE)


def parse_srid(crs_declared: str | None) -> int | None:
    """"EPSG:4326" / "epsg: 4326" / "EPSG 4326" -> 4326. Anything else
    (including a recognizable-sounding but non-EPSG-coded name like "WGS84"
    with no number, or free text) -> None. A bare number alone is NOT
    accepted either -- "4326" without the "EPSG" prefix is not an
    unambiguous declaration, it could be anything from a dataset's own
    internal ID scheme."""
    if not crs_declared:
        return None
    match = _EPSG_PATTERN.match(crs_declared)
    if not match:
        return None
    return int(match.group(1))
