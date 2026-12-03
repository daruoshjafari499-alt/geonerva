"""Pure local runner; persistence is intentionally left for a future migration."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from .models import AnalysisRequest, AnalysisResult, RuntimeEnvironment
from .registry import AlgorithmRegistry, input_snapshot_hash, parameter_hash, sha256_hash


class AlgorithmRunner:
    def __init__(self, registry: AlgorithmRegistry, *, environment: RuntimeEnvironment) -> None:
        self.registry = registry
        self.environment = environment

    def run(self, request: AnalysisRequest, records: list[dict[str, Any]], *, execution_id: str | None = None) -> AnalysisResult:
        if request.interface_name != "geonerva.scientific-analysis":
            raise ValueError("unsupported analysis interface")
        if request.input_manifest.observation_set_id != request.observation_set_id:
            raise ValueError("input manifest observation set does not match request")
        if request.input_manifest.parameter_hash != parameter_hash(request.parameters):
            raise ValueError("parameter hash does not match request parameters")
        expected_snapshot = input_snapshot_hash(records, request.input_schema_version)
        if request.input_manifest.input_snapshot_hash != expected_snapshot:
            raise ValueError("input snapshot hash does not match canonical records")
        definition, implementation = self.registry.get(request.algorithm_id, request.algorithm_version)
        if definition.input_schema_version != request.input_schema_version:
            raise ValueError("input schema version is incompatible with algorithm")
        output = implementation(records, request.parameters)
        output_hash = sha256_hash(output)
        warnings = [w for group in output.get("groups", []) for w in group.get("warnings", [])]
        limitations = [l for group in output.get("groups", []) for l in group.get("limitations", [])]
        now = datetime.now(timezone.utc).isoformat()
        return AnalysisResult(
            interface_name="geonerva.scientific-analysis",
            interface_version=request.interface_version,
            request_id=request.request_id,
            result_id=str(uuid4()),
            execution_id=execution_id or str(uuid4()),
            algorithm_id=request.algorithm_id,
            algorithm_version=request.algorithm_version,
            output_schema_id=definition.definition.output_schema_id,
            output_schema_version=definition.output_schema_version,
            status="partial" if limitations else "completed",
            output={"canonical_json_version": "1.0.0", "output_hash": output_hash, "data": output},
            warnings=warnings,
            limitations=limitations,
            provenance={"input_manifest": request.input_manifest.model_dump(mode="json"), "executed_at": now, "environment": self.environment.model_dump(mode="json")},
            human_review_required=False,
            review_status="unreviewed",
            output_hash=output_hash,
            scientific_status="ready_with_limitations" if limitations else "ready",
        )
