"""Preliminary, non-authoritative dataset-type detection (Sprint 2 Part 2
directive §6). Rule-based and transparent on purpose -- no ML classifier.
Every result is phrased as a suggestion, never a claim; the caller is
responsible for keeping that framing in the finding message.
"""
from __future__ import annotations

import pandas as pd

# Deliberately conservative, case-insensitive substring matches. False
# negatives (missing a real assay file) are preferable to false positives
# that could make a user trust an incorrect label.
ASSAY_INDICATOR_COLUMNS = {"sample_id", "sampleid", "sample id", "sample_no", "au", "ag", "cu", "pb", "zn", "ppm", "ppb", "assay"}
DRILLHOLE_INDICATOR_COLUMNS = {"hole_id", "holeid", "hole id", "from", "to", "lithology", "collar"}


def _normalized_columns(df: pd.DataFrame) -> set[str]:
    return {str(c).strip().lower() for c in df.columns}


def detect_possible_type(df: pd.DataFrame) -> tuple[str | None, list[str]]:
    """Returns (possible_type, matched_indicator_columns). possible_type is
    one of 'assay', 'drillhole', or None -- never returned as a certainty."""
    cols = _normalized_columns(df)

    assay_matches = sorted(cols & ASSAY_INDICATOR_COLUMNS)
    drillhole_matches = sorted(cols & DRILLHOLE_INDICATOR_COLUMNS)

    # Drillhole checked first: Hole_ID/From/To is a stronger, more specific
    # signal than a single overlapping token could be for assay.
    if len(drillhole_matches) >= 2:
        return "drillhole", drillhole_matches
    if len(assay_matches) >= 2:
        return "assay", assay_matches
    return None, []
