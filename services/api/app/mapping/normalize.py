"""
Column-name normalization for matching purposes ONLY (Sprint 2 Part 3
directive §10). This never touches the source dataset's actual column
names -- it produces a throwaway comparison key used exclusively inside the
mapping engine.
"""
import re

_NORMALIZE_PATTERN = re.compile(r"[\s_\-]+")


def normalize_column_name(name: str) -> str:
    """" Sample_ID ", "sample id", "Sample-ID" -> "sample id" (collapsed,
    lowercased, trimmed). Used only as a lookup key; the original `name`
    string is never modified or returned in its place."""
    return _NORMALIZE_PATTERN.sub(" ", name.strip().lower()).strip()
