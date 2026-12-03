"""Default local registry wiring for the existing descriptive statistics algorithm."""
from __future__ import annotations

from .descriptive_statistics import compute_descriptive_statistics
from .models import AlgorithmDefinition, AlgorithmVersion, RuntimeEnvironment
from .registry import AlgorithmRegistry


def build_default_registry() -> AlgorithmRegistry:
    registry = AlgorithmRegistry()
    definition = AlgorithmDefinition(
        algorithm_id="descriptive-statistics",
        name="Descriptive Statistics",
        domain="descriptive_statistics",
        purpose="Summarise Canonical Assay projections without imputation",
        input_schema_id="laboratory-assay-records",
        output_schema_id="descriptive-statistics-result",
    )
    registry.register(
        AlgorithmVersion(
            algorithm_id="descriptive-statistics",
            version="0.1.0",
            input_schema_version="1.0.0",
            output_schema_version="1.0.0",
            implementation_ref="local:descriptive_statistics",
            artifact_digest="sha256:local-phase-a-descriptive-statistics",
            status="experimental",
            definition=definition,
        ),
        compute_descriptive_statistics,
    )
    return registry


def default_runtime_environment() -> RuntimeEnvironment:
    return RuntimeEnvironment(
        python_version="3.12",
        dependency_lock_hash="sha256:local-unpinned",
        os_runtime="linux",
        numeric_precision_policy="decimal-input-float-output-v1",
        timezone="UTC",
        execution_service_version="phase-d-local-1",
        secret_names_present=[],
    )
