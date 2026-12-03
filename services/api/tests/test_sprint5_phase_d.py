import unittest
from datetime import datetime, timezone
from unittest.mock import Mock

from fastapi import HTTPException

from app.main import app
from app.routers.scientific_execution import _assert_project
from app.scientific_analysis.models import (
    AlgorithmExecution,
    AnalysisRequest,
    AnalysisResult,
    ExecutionStageTrace,
    InputManifest,
    RuntimeEnvironment,
    ScientificExecutionContext,
)
from app.scientific_analysis.persistence import ScientificPersistenceRepository


class Query:
    def __init__(self, data=None):
        self.data = data or []
        self.inserted = None
        self.calls = []

    def select(self, *fields):
        self.calls.append(("select", fields))
        return self

    def insert(self, value):
        self.calls.append(("insert", value))
        self.inserted = value
        return self

    def eq(self, key, value):
        self.calls.append(("eq", key, value))
        return self

    def order(self, *args, **kwargs):
        self.calls.append(("order", args, kwargs))
        return self

    def limit(self, value):
        self.calls.append(("limit", value))
        return self

    def range(self, start, end):
        self.calls.append(("range", start, end))
        return self

    def execute(self):
        return Mock(data=[self.inserted] if self.inserted is not None else self.data)


class FakeClient:
    def __init__(self):
        self.tables = {}

    def table(self, name):
        return self.tables.setdefault(name, Query())


class PhaseDPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.repo = ScientificPersistenceRepository(self.client)
        now = datetime.now(timezone.utc)
        env = RuntimeEnvironment(
            python_version="3.12", dependency_lock_hash="sha256:test", os_runtime="linux",
            numeric_precision_policy="decimal-input-float-output-v1", timezone="UTC",
            execution_service_version="test", secret_names_present=[],
        )
        params = {"analyte": "Au"}
        manifest = InputManifest(
            observation_set_id="set-1", observation_set_version=1, input_schema_version="1.0.0",
            parameter_hash="sha256:" + "a" * 64, input_snapshot_hash="sha256:" + "b" * 64,
            comparability_rule_set_version="cmp-1.0.0",
        )
        trace = [ExecutionStageTrace(stage_name="scientific_readiness", status="completed", started_at=now, completed_at=now)]
        self.execution = AlgorithmExecution(
            execution_id="exec-1", project_id="project-1", algorithm_id="descriptive-statistics", algorithm_version="0.1.0",
            input_schema_id="laboratory-assay-records", input_schema_version="1.0.0", input_manifest=manifest,
            input_snapshot_hash=manifest.input_snapshot_hash, parameter_hash=manifest.parameter_hash, parameters=params,
            environment=env, status="completed", output_schema_id="stats", output_schema_version="1.0.0",
            output_hash="sha256:" + "c" * 64, output_payload={"data": {}}, created_by="synthetic", created_at=now,
            context_id="ctx-1", execution_configuration_hash="sha256:" + "d" * 64,
            readiness_status="ready", trace=trace,
        )
        self.context = ScientificExecutionContext(
            context_id="ctx-1", execution_id="exec-1", project_id="project-1", request_id="request-1",
            input_manifest=manifest, algorithm_id="descriptive-statistics", algorithm_version="0.1.0",
            parameter_hash=manifest.parameter_hash, input_snapshot_hash=manifest.input_snapshot_hash,
            execution_configuration_hash="sha256:" + "d" * 64, runtime_environment=env, trace=trace,
            status="completed", created_at=now,
        )
        self.result = AnalysisResult(
            interface_name="geonerva.scientific-analysis", interface_version="1.0.0", request_id="request-1",
            result_id="result-1", execution_id="exec-1", algorithm_id="descriptive-statistics", algorithm_version="0.1.0",
            output_schema_id="stats", output_schema_version="1.0.0", status="completed", output={"data": {}},
            warnings=[], limitations=[], provenance={"synthetic": True}, human_review_required=False,
            output_hash="sha256:" + "c" * 64,
        )

    def test_execution_and_result_are_persisted_as_separate_records(self):
        persisted = self.repo.persist_outcome(execution=self.execution, context=self.context, result=self.result, evidence_references=[])
        self.assertEqual(persisted, {"execution_id": "exec-1", "result_id": "result-1"})
        execution_row = self.client.tables["scientific_algorithm_executions"].inserted
        result_row = self.client.tables["scientific_analysis_results"].inserted
        self.assertEqual(execution_row["execution_id"], "exec-1")
        self.assertEqual(result_row["result_id"], "result-1")
        self.assertEqual(result_row["execution_id"], "exec-1")
        self.assertNotEqual(result_row["result_id"], result_row["execution_id"])

    def test_project_path_mismatch_is_rejected_before_persistence(self):
        with self.assertRaises(HTTPException) as error:
            _assert_project("project-a", "project-b")
        self.assertEqual(error.exception.status_code, 422)

    def test_reads_are_project_scoped_and_bounded(self):
        self.client.tables["scientific_algorithm_executions"] = Query([{"execution_id": "exec-1", "project_id": "project-1"}])
        row = self.repo.get_execution("project-1", "exec-1")
        self.assertEqual(row["project_id"], "project-1")
        self.assertTrue(any(call[0] == "eq" and call[1] == "project_id" for call in self.client.tables["scientific_algorithm_executions"].calls))

    def test_scientific_router_is_registered(self):
        paths = {route.path for route in app.routes}
        self.assertIn("/api/v1/projects/{project_id}/scientific/executions", paths)
        self.assertIn("/api/v1/projects/{project_id}/scientific/executions/{execution_id}/result", paths)


if __name__ == "__main__":
    unittest.main()
