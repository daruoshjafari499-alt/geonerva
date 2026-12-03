"""
Validation Engine (Sprint 2 Part 2 directive §2) -- orchestrates the generic
validators and the (currently three) domain validators. One engine, pluggable
validators, not a separate engine per scientific domain.

SOURCE DATA -> VALIDATION -> VALIDATION RESULTS. Never SOURCE DATA -> AUTOMATIC
MODIFICATION: nothing in this module writes back to the source file or the
DataFrame it derives from.
"""
from __future__ import annotations

import pandas as pd

from app.validation.data_quality_validator import validate_data_quality
from app.validation.domain.assay import validate_assay
from app.validation.domain.coordinate import has_coordinate_like_columns, validate_coordinates
from app.validation.domain.detection import detect_possible_type
from app.validation.domain.drillhole import validate_drillhole
from app.validation.file_validator import (
    SUPPORTED_STRUCTURED_EXTENSIONS,
    requires_async_processing,
    validate_file,
)
from app.validation.profiling import profile_dataframe
from app.validation.rules import make_finding
from app.validation.structural_validator import parse_tabular_file, validate_structure
from app.validation.types import Finding, ValidationRunResult


def run_dataset_validation(*, content: bytes, extension: str, file_size: int) -> ValidationRunResult:
    """Full pipeline for a structured dataset (csv/xlsx/xls). For documents
    (pdf/docx/txt) and images, only file-level validation applies for now --
    call validate_file() directly; there is no structural/domain step for
    unstructured content yet.
    """
    findings: list[Finding] = list(validate_file(file_size=file_size, extension=extension, sha256_hash=None))

    if any(f.rule_code in ("FILE_EMPTY", "UNSUPPORTED_FILE_TYPE") for f in findings):
        return ValidationRunResult(validation_type="full", findings=findings)

    if requires_async_processing(file_size) or extension not in SUPPORTED_STRUCTURED_EXTENSIONS:
        return ValidationRunResult(validation_type="full", findings=findings)

    try:
        df = parse_tabular_file(content, extension)
    except ValueError as exc:
        findings.append(make_finding("MALFORMED_TABULAR_STRUCTURE", str(exc)))
        return ValidationRunResult(validation_type="full", findings=findings)

    findings += validate_structure(df)
    if any(f.rule_code in ("NO_COLUMNS_DETECTED",) for f in findings):
        return ValidationRunResult(validation_type="full", findings=findings, profile=None)

    findings += validate_data_quality(df)

    possible_type, matched_columns = detect_possible_type(df)
    if possible_type == "assay":
        findings.append(make_finding(
            "POSSIBLE_ASSAY_DATASET",
            f"Column names ({', '.join(matched_columns)}) suggest this may be an assay/geochemistry "
            "dataset. This is a suggestion only and requires confirmation.",
            metadata={"matched_columns": matched_columns},
        ))
        findings += validate_assay(df)
    elif possible_type == "drillhole":
        findings.append(make_finding(
            "POSSIBLE_DRILLHOLE_DATASET",
            f"Column names ({', '.join(matched_columns)}) suggest this may be a drillhole/logging "
            "dataset. This is a suggestion only and requires confirmation.",
            metadata={"matched_columns": matched_columns},
        ))
        findings += validate_drillhole(df)

    if has_coordinate_like_columns(df):
        findings += validate_coordinates(df)

    profile = profile_dataframe(df)
    return ValidationRunResult(validation_type="full", findings=findings, profile=profile)
