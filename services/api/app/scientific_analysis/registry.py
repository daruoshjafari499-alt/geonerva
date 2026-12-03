"""Code-backed registry with immutable published definitions."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime, timezone
from decimal import Decimal
from collections.abc import Mapping
from typing import Any, Callable

from .models import AlgorithmVersion

CANONICAL_JSON_VERSION = "2.0.0"
_DECIMAL_TAG = "__geonerva_decimal__"
_FLOAT_TAG = "__geonerva_float__"
_DATE_TAG = "__geonerva_date__"
_DATETIME_TAG = "__geonerva_datetime__"


def _canonical_value(value: Any) -> Any:
    """Convert supported scientific values explicitly; reject lossy fallbacks."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Decimal NaN or Infinity is not allowed in canonical scientific input")
        normalized = value.normalize()
        decimal_text = "0" if normalized == 0 else format(normalized, "f")
        return {_DECIMAL_TAG: decimal_text}
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("float NaN or Infinity is not allowed in canonical scientific input")
        return {_FLOAT_TAG: repr(value)}
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("naive datetime is not allowed; provide an explicit timezone")
        utc_value = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        return {_DATETIME_TAG: utc_value}
    if isinstance(value, date):
        return {_DATE_TAG: value.isoformat()}
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("canonical scientific mappings must use string keys")
        return {key: _canonical_value(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_canonical_value(item) for item in value]
    raise TypeError(f"unsupported type for canonical scientific hashing: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    canonical = _canonical_value(value)
    return json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256_hash(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def canonical_input_snapshot(records: list[dict[str, Any]], schema_version: str) -> dict[str, Any]:
    """Canonicalize records under version 2.0.0 without changing their values.

    Decimal trailing zeros are normalized because the scientific policy treats
    Decimal values by numeric value; Decimal remains tagged and distinct from a
    string. Qualified/raw/status/unit/method/provenance fields remain included.
    """
    status_order = {"reported": 0, "qualified": 1, "below_detection": 2, "above_quantification": 3, "missing": 4, "not_reported": 5}

    def record_key(record: dict[str, Any]) -> tuple[str, str, str, str, int, str, str]:
        status = record.get("result_status")
        return (
            canonical_json(record.get("analyte")), canonical_json(record.get("method_context_id")),
            canonical_json(record.get("unit")), canonical_json(record.get("comparability_group")),
            status_order.get(status, 99) if isinstance(status, str) else 99,
            canonical_json(record.get("value_raw")), canonical_json(record),
        )

    return {
        "canonicalization_version": CANONICAL_JSON_VERSION,
        "schema_version": schema_version,
        "records": sorted(records, key=record_key),
    }


def input_snapshot_hash(records: list[dict[str, Any]], schema_version: str) -> str:
    return sha256_hash(canonical_input_snapshot(records, schema_version))


def parameter_hash(parameters: dict[str, Any]) -> str:
    return sha256_hash(parameters)


class AlgorithmRegistry:
    def __init__(self) -> None:
        self._versions: dict[tuple[str, str], tuple[AlgorithmVersion, Callable[..., dict[str, Any]]]] = {}

    def register(self, version: AlgorithmVersion, implementation: Callable[..., dict[str, Any]]) -> None:
        key = (version.algorithm_id, version.version)
        if key in self._versions:
            raise ValueError("algorithm version is already registered and immutable")
        self._versions[key] = (version, implementation)

    def get(self, algorithm_id: str, version: str) -> tuple[AlgorithmVersion, Callable[..., dict[str, Any]]]:
        try:
            return self._versions[(algorithm_id, version)]
        except KeyError as exc:
            raise KeyError(f"unknown algorithm version: {algorithm_id}@{version}") from exc

    def list_versions(self) -> list[AlgorithmVersion]:
        """Return published definitions in a stable order for API discovery."""
        return [version for version, _ in sorted(self._versions.values(), key=lambda item: (item[0].algorithm_id, item[0].version))]
