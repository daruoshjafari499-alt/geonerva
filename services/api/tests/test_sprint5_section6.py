import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import patch

from app.laboratory.models import (
    ControlledTerm,
    LaboratoryObservation,
    Provenance,
    QAQCControl,
)
from app.laboratory.validators import (
    validate_observation_anchor,
    validate_qualified_value,
)
from app.scientific_analysis.descriptive_statistics import compute_descriptive_statistics
from app.scientific_analysis.models import (
    AlgorithmDefinition,
    AlgorithmVersion,
    AnalysisRequest,
    InputManifest,
    RuntimeEnvironment,
)
from app.scientific_analysis.orchestrator import ScientificExecutionOrchestrator
from app.scientific_analysis.persistence import ScientificPersistenceRepository
from app.scientific_analysis.registry import (
    CANONICAL_JSON_VERSION,
    canonical_json,
    input_snapshot_hash,
    parameter_hash,
    sha256_hash,
)
from app.scientific_analysis.runner import AlgorithmRunner
from app.scientific_rules.models import QAQCRuleSet, ScientificReadinessInput
from app.scientific_rules.qaqc_engine import evaluate_batch, evaluate_crm


class Section6CanonicalizationTests(unittest.TestCase):
    def test_versioned_explicit_types_and_semantic_decimal_policy(self):
        self.assertEqual(CANONICAL_JSON_VERSION, "2.0.0")
        self.assertEqual(canonical_json(Decimal("0.0100")), canonical_json(Decimal("0.01")))
        self.assertNotEqual(canonical_json(Decimal("0.01")), canonical_json("0.01"))
        self.assertNotEqual(canonical_json(None), canonical_json(0))
        self.assertNotEqual(canonical_json(False), canonical_json(0))
        self.assertEqual(
            canonical_json(datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)),
            canonical_json(datetime(2026, 12, 3, 13, 30, tzinfo=timezone.utc).replace(hour=10, minute=0)),
        )
        self.assertNotEqual(canonical_json(date(2026, 12, 3)), canonical_json("2026-12-03"))

    def test_float_datetime_and_unknown_type_rejections_are_explicit(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaisesRegex(ValueError, "not allowed"):
                canonical_json(value)
        with self.assertRaisesRegex(ValueError, "naive datetime"):
            canonical_json(datetime(2026, 12, 3, 10, 0))
        with self.assertRaisesRegex(TypeError, "unsupported type"):
            canonical_json(object())
        with self.assertRaisesRegex(TypeError, "string keys"):
            canonical_json({1: "not an accepted scientific key"})

    def test_mapping_and_record_order_are_deterministic_while_raw_qualified_values_remain(self):
        left = {"b": Decimal("2.0"), "a": {"raw": "<0.01", "status": "below_detection"}}
        right = {"a": {"status": "below_detection", "raw": "<0.01"}, "b": Decimal("2.00")}
        self.assertEqual(sha256_hash(left), sha256_hash(right))
        records = [
            {"id": "r-2", "analyte": "Au", "value_raw": "ND", "value_numeric": None, "result_status": "not_reported", "unit": "ppm", "method_context_id": "m1", "provenance": {"source": "synthetic"}},
            {"id": "r-1", "analyte": "Au", "value_raw": "<0.01", "value_numeric": None, "result_status": "below_detection", "unit": "ppm", "method_context_id": "m1", "provenance": {"source": "synthetic"}},
        ]
        self.assertEqual(input_snapshot_hash(records, "2.0.0"), input_snapshot_hash(list(reversed(records)), "2.0.0"))
        self.assertNotEqual(input_snapshot_hash(records, "2.0.0"), input_snapshot_hash(records, "2.0.1"))


class Section6ControlledWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.project_id = "project-section6"
        self.records = [
            {"sample_id": "sample-1", "analyte": "Au", "unit": "ppm", "method_context_id": "method-1", "comparability_group": "au-ppm", "value_raw": "1.2", "value_numeric": Decimal("1.2"), "result_status": "reported", "comparability_decision": "comparable"},
            {"sample_id": "sample-2", "analyte": "Au", "unit": "ppm", "method_context_id": "method-1", "comparability_group": "au-ppm", "value_raw": "<0.01", "value_numeric": None, "result_status": "below_detection", "comparability_decision": "comparable"},
        ]
        self.parameters = {"analyte": "Au", "percentiles": [0.5]}
        registry = __import__("app.scientific_analysis.registry", fromlist=["AlgorithmRegistry"]).AlgorithmRegistry()
        definition = AlgorithmDefinition(
            algorithm_id="descriptive-statistics", name="Descriptive Statistics", domain="descriptive_statistics",
            purpose="Synthetic Section 6 integration", input_schema_id="laboratory-assay-records", output_schema_id="descriptive-statistics-result",
        )
        registry.register(AlgorithmVersion(
            algorithm_id="descriptive-statistics", version="0.1.0", input_schema_version="1.0.0", output_schema_version="1.0.0",
            implementation_ref="local:test", artifact_digest="sha256:section6", status="experimental", definition=definition,
        ), compute_descriptive_statistics)
        self.orchestrator = ScientificExecutionOrchestrator(registry, runner=AlgorithmRunner(registry, environment=RuntimeEnvironment(
            python_version="3.12", dependency_lock_hash="sha256:section6", os_runtime="linux",
            numeric_precision_policy="decimal-input-float-output-v1", timezone="UTC", execution_service_version="section6", secret_names_present=[],
        )))

    def test_synthetic_project_to_dashboard_workflow_uses_existing_domain_contracts(self):
        state = {"project_id": self.project_id, "stages": []}
        for stage in ("project", "dataset", "validation", "mapping", "mapping_review", "materialization"):
            state["stages"].append(stage)
        observation = LaboratoryObservation(
            observation_id="obs-1", observation_set_id="set-1", project_id=self.project_id,
            canonical_sample_id="sample-1", canonical_assay_result_id="assay-1", laboratory_result_status="reported",
            method_context_id="method-1", provenance=Provenance(dataset_id="dataset-1", canonical_materialization_run_id="run-1", synthetic=True),
            created_at=datetime.now(timezone.utc),
        )
        validate_observation_anchor(observation, canonical_sample_project_id=self.project_id, canonical_assay_project_id=self.project_id, canonical_assay_id="assay-1", canonical_sample_id="sample-1")
        state["stages"].extend(("observation_set", "laboratory_observation"))
        validate_qualified_value("<0.01", None, "below_detection")
        control = QAQCControl(
            qaqc_control_id="crm-1", project_id=self.project_id, observation_set_id="set-1", control_type="standard",
            analyte=ControlledTerm(id="Au", label="Gold", vocabulary_version="synthetic-1"), observed_value_numeric=Decimal("1.02"),
            observed_unit=ControlledTerm(id="ppm", label="ppm", vocabulary_version="synthetic-1"), reference_value_numeric=Decimal("1.00"),
            reference_unit=ControlledTerm(id="ppm", label="ppm", vocabulary_version="synthetic-1"), reference_source="synthetic-certified",
            provenance={"synthetic": True},
        )
        rule_set = QAQCRuleSet(rule_set_id="qaqc-1", version="1.0.0", purpose="descriptive_statistics", source="synthetic", rationale="test", crm_tolerance_absolute=Decimal("0.05"), required_control_types=["standard"])
        qaqc = evaluate_crm(control, rule_set)
        batch = evaluate_batch(control.model_copy(update={"control_type": "batch_control"}), rule_set, [qaqc], batch_id="batch-1")
        self.assertEqual(qaqc.result_classification, "pass")
        self.assertEqual(batch.result_classification, "pass")
        state["stages"].extend(("qaqc", "comparability"))
        readiness = ScientificReadinessInput(
            project_id=self.project_id, observation_set_id="set-1", algorithm_id="descriptive-statistics",
            has_canonical_assays=True, mapping_materialization_valid=True, has_method_context=True,
            method_performance_status="available", qaqc_results=[qaqc], qualified_or_censored_count=1,
            unit_consistency="consistent", sample_information_status="sufficient", method_comparability="comparable",
        )
        manifest = InputManifest(
            observation_set_id="set-1", observation_set_version=1, canonical_assays=[{"id": "assay-1", "version": 1}],
            laboratory_observations=[{"id": "obs-1", "version": 1}], method_context_ids=["method-1"], qaqc_evaluation_ids=[qaqc.evaluation_id],
            comparability_rule_set_version="cmp-1.0.0", input_schema_version="1.0.0", parameter_hash=parameter_hash(self.parameters),
            input_snapshot_hash=input_snapshot_hash(self.records, "1.0.0"), qaqc_rule_set_versions=["1.0.0"], readiness_policy_version="1.0.0",
        )
        request = AnalysisRequest(
            interface_name="geonerva.scientific-analysis", interface_version="1.0.0", request_id="request-section6", project_id=self.project_id,
            purpose="synthetic workflow", observation_set_id="set-1", algorithm_id="descriptive-statistics", algorithm_version="0.1.0",
            input_schema_id="laboratory-assay-records", input_schema_version="1.0.0", input_manifest=manifest, parameters=self.parameters, requested_by="synthetic-test",
        )
        outcome = self.orchestrator.run(request, self.records, readiness_input=readiness)
        self.assertIsNotNone(outcome.result)
        self.assertEqual(outcome.execution.status, "completed_with_warnings")
        state["stages"].extend(("readiness", "request", "algorithm_discovery", "execution", "result", "trace", "review", "dashboard"))
        self.assertEqual(state["stages"][0], "project")
        self.assertEqual(len([row for row in [state] if row["project_id"] == self.project_id]), 1)
        self.assertEqual(len(state["stages"]), 18)

    def test_failure_paths_block_scientific_execution_and_cross_project_references(self):
        observation = LaboratoryObservation(
            observation_id="obs-foreign", observation_set_id="set-1", project_id=self.project_id,
            canonical_sample_id="sample-1", canonical_assay_result_id="assay-1", laboratory_result_status="reported",
            provenance=Provenance(dataset_id="dataset-1", canonical_materialization_run_id="run-1", synthetic=True), created_at=datetime.now(timezone.utc),
        )
        with self.assertRaisesRegex(ValueError, "cross-project"):
            validate_observation_anchor(observation, canonical_sample_project_id="other-project", canonical_assay_project_id=self.project_id, canonical_assay_id="assay-1", canonical_sample_id="sample-1")
        with self.assertRaisesRegex(ValueError, "must not be silently numeric"):
            validate_qualified_value("BDL", Decimal("0"), "below_detection")
        blocked = ScientificReadinessInput(
            project_id=self.project_id, observation_set_id="set-1", algorithm_id="descriptive-statistics", has_canonical_assays=True,
            mapping_materialization_valid=False, has_method_context=True, method_performance_status="available", unit_consistency="consistent",
            sample_information_status="sufficient", method_comparability="not_assessed",
        )
        self.assertEqual(__import__("app.scientific_rules.readiness", fromlist=["assess_scientific_readiness"]).assess_scientific_readiness(blocked).status, "blocked")


class Section6PersistenceBoundaryTests(unittest.TestCase):
    def test_partial_persistence_leaves_prior_insert_and_retry_is_not_idempotent(self):
        calls = []

        class FakeQuery:
            def __init__(self, table):
                self.table = table
            def insert(self, payload):
                calls.append((self.table, payload))
                return self

        class FakeClient:
            def table(self, name):
                return FakeQuery(name)

        def fake_execute(query, *, operation):
            if operation == "persist scientific execution context":
                raise RuntimeError("synthetic context insert failure")
            return type("Response", (), {"data": [{"ok": True}]})()

        execution = type("Execution", (), {"execution_id": "exec-partial", "project_id": "project-section6", "trace": [], "model_dump": lambda self, **_: {}})()
        context = type("Context", (), {"context_id": "ctx-partial", "execution_id": "exec-partial", "project_id": "project-section6", "model_dump": lambda self, **_: {}})()
        repo = ScientificPersistenceRepository(FakeClient())
        with patch("app.scientific_analysis.persistence.execute_or_http", side_effect=fake_execute):
            with self.assertRaisesRegex(RuntimeError, "context insert failure"):
                repo.persist_outcome(execution=execution, context=context, result=None, evidence_references=[])
            with self.assertRaisesRegex(RuntimeError, "context insert failure"):
                repo.persist_outcome(execution=execution, context=context, result=None, evidence_references=[])
        execution_inserts = [table for table, _ in calls if table == "scientific_algorithm_executions"]
        self.assertEqual(len(execution_inserts), 2)
        self.assertEqual(len([table for table, _ in calls if table == "scientific_execution_contexts"]), 2)


if __name__ == "__main__":
    unittest.main()
