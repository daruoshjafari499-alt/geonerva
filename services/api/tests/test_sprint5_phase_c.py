import unittest
from datetime import datetime, timezone

from app.scientific_analysis.descriptive_statistics import compute_descriptive_statistics
from app.scientific_analysis.models import (
    AlgorithmDefinition,
    AlgorithmVersion,
    AnalysisRequest,
    InputManifest,
    RuntimeEnvironment,
    ScientificEvidenceReference,
    ScientificReviewEvent,
)
from app.scientific_analysis.orchestrator import ScientificExecutionOrchestrator
from app.scientific_analysis.registry import AlgorithmRegistry, input_snapshot_hash, parameter_hash
from app.scientific_analysis.runner import AlgorithmRunner
from app.scientific_rules.models import ScientificReadinessInput


class PhaseCOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            {"sample_id": "s1", "analyte": "Au", "unit": "ppm", "method_context_id": "m1", "comparability_group": None, "value_numeric": 1, "value_raw": "1", "result_status": "reported", "comparability_decision": "comparable"},
            {"sample_id": "s2", "analyte": "Au", "unit": "ppm", "method_context_id": "m1", "comparability_group": None, "value_numeric": 2, "value_raw": "2", "result_status": "reported", "comparability_decision": "comparable"},
            {"sample_id": "s3", "analyte": "Au", "unit": "ppm", "method_context_id": "m1", "comparability_group": None, "value_numeric": None, "value_raw": "<0.01", "result_status": "below_detection", "comparability_decision": "comparable"},
        ]
        self.parameters = {"analyte": "Au", "percentiles": [0.5]}
        self.registry = AlgorithmRegistry()
        definition = AlgorithmDefinition(
            algorithm_id="descriptive-statistics", name="Descriptive Statistics", domain="descriptive_statistics",
            purpose="Synthetic Phase C", input_schema_id="laboratory-assay-records", output_schema_id="descriptive-statistics-result",
        )
        self.registry.register(AlgorithmVersion(
            algorithm_id="descriptive-statistics", version="0.1.0", input_schema_version="1.0.0",
            output_schema_version="1.0.0", implementation_ref="local:test", artifact_digest="sha256:test",
            status="experimental", definition=definition,
        ), compute_descriptive_statistics)
        self.environment = RuntimeEnvironment(
            python_version="3.12", dependency_lock_hash="sha256:test", os_runtime="linux",
            numeric_precision_policy="decimal-input-float-output-v1", timezone="UTC",
            execution_service_version="phase-c-test", secret_names_present=[],
        )
        self.runner = AlgorithmRunner(self.registry, environment=self.environment)
        self.orchestrator = ScientificExecutionOrchestrator(self.registry, runner=self.runner)
        self.manifest = InputManifest(
            observation_set_id="set-c", observation_set_version=1,
            canonical_assays=[{"id": "assay-1", "version": 1}],
            laboratory_observations=[{"id": "obs-1", "version": 1}],
            method_context_ids=["m1"], qaqc_evaluation_ids=[], comparability_rule_set_version="cmp-1.0.0",
            input_schema_version="1.0.0", parameter_hash=parameter_hash(self.parameters),
            input_snapshot_hash=input_snapshot_hash(self.records, "1.0.0"),
            qaqc_rule_set_versions=["qaqc-1.0.0"], readiness_policy_version="1.0.0",
        )
        self.request = AnalysisRequest(
            interface_name="geonerva.scientific-analysis", interface_version="1.0.0", request_id="req-c",
            project_id="project-c", purpose="synthetic Phase C", observation_set_id="set-c",
            algorithm_id="descriptive-statistics", algorithm_version="0.1.0", input_schema_id="laboratory-assay-records",
            input_schema_version="1.0.0", input_manifest=self.manifest, parameters=self.parameters,
            requested_by="synthetic-test",
        )

    def readiness(self, **overrides):
        values = dict(
            project_id="project-c", observation_set_id="set-c", algorithm_id="descriptive-statistics",
            has_canonical_assays=True, mapping_materialization_valid=True, has_method_context=True,
            method_performance_status="available", qualified_or_censored_count=1, unit_consistency="consistent",
            sample_information_status="sufficient", method_comparability="comparable",
            allow_qaqc_warnings=True, allow_qaqc_failures=False,
        )
        values.update(overrides)
        return ScientificReadinessInput(**values)

    def test_ready_orchestration_produces_execution_context_trace_and_result(self):
        evidence = ScientificEvidenceReference(
            reference_id="eref-1", project_id="project-c", evidence_id="ev-1", evidence_version=1,
            target_type="analysis_result", target_id="pending", relation="DERIVED_FROM", reason="synthetic",
            created_at=datetime.now(timezone.utc), provenance={"synthetic": True},
        )
        outcome = self.orchestrator.run(self.request, self.records, readiness_input=self.readiness(), evidence_references=[evidence])
        self.assertIsNotNone(outcome.result)
        self.assertEqual(outcome.execution.status, "completed_with_warnings")
        self.assertEqual(outcome.execution.execution_id, outcome.result.execution_id)
        self.assertEqual(outcome.execution.output_hash, outcome.result.output_hash)
        self.assertEqual(outcome.context.input_snapshot_hash, input_snapshot_hash(self.records, "1.0.0"))
        self.assertTrue({s.stage_name for s in outcome.context.trace} >= {"scientific_readiness", "statistics_input_preparation", "algorithm_runner"})

    def test_blocked_readiness_never_invokes_runner_and_has_no_result(self):
        outcome = self.orchestrator.run(
            self.request, self.records,
            readiness_input=self.readiness(method_comparability="not_comparable"),
        )
        self.assertIsNone(outcome.result)
        self.assertEqual(outcome.execution.status, "blocked")
        self.assertTrue(any(s.status == "blocked" for s in outcome.execution.trace))

    def test_same_configuration_rerun_has_new_execution_id_and_same_output_hash(self):
        first = self.orchestrator.run(self.request, self.records, readiness_input=self.readiness())
        second = self.orchestrator.run(self.request.model_copy(update={"request_id": "req-c-2"}), self.records, readiness_input=self.readiness(), supersedes_execution_id=first.execution.execution_id)
        self.assertNotEqual(first.execution.execution_id, second.execution.execution_id)
        self.assertEqual(first.result.output_hash, second.result.output_hash)
        self.assertEqual(second.execution.supersedes_execution_id, first.execution.execution_id)

    def test_backend_hashes_override_advisory_request_hashes(self):
        request = self.request.model_copy(update={"input_manifest": self.manifest.model_copy(update={
            "parameter_hash": "sha256:" + "f" * 64,
            "input_snapshot_hash": "sha256:" + "e" * 64,
        })})
        outcome = self.orchestrator.run(request, self.records, readiness_input=self.readiness())
        self.assertEqual(outcome.execution.parameter_hash, parameter_hash(self.parameters))
        self.assertEqual(outcome.execution.input_snapshot_hash, input_snapshot_hash(self.records, "1.0.0"))
        self.assertNotEqual(outcome.execution.parameter_hash, "sha256:" + "f" * 64)
        self.assertNotEqual(outcome.execution.input_snapshot_hash, "sha256:" + "e" * 64)

    def test_scientific_review_is_append_only_and_validates_target(self):
        outcome = self.orchestrator.run(self.request, self.records, readiness_input=self.readiness())
        review = ScientificReviewEvent(
            review_event_id="review-1", project_id="project-c", target_type="analysis_result",
            target_id=outcome.result.execution_id, target_version=1, decision="ACCEPT", reason="synthetic",
            reviewer_reference="reviewer-synthetic", review_timestamp=datetime.now(timezone.utc),
        )
        ScientificExecutionOrchestrator.validate_review_target(review, execution=outcome.execution, result=outcome.result)
        with self.assertRaises(ValueError):
            ScientificExecutionOrchestrator.validate_review_target(review.model_copy(update={"project_id": "other"}), execution=outcome.execution, result=outcome.result)


if __name__ == "__main__":
    unittest.main()
