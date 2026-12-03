import unittest

from app.scientific_analysis.descriptive_statistics import compute_descriptive_statistics
from app.scientific_analysis.models import (
    AlgorithmDefinition,
    AlgorithmVersion,
    AnalysisRequest,
    InputManifest,
    RuntimeEnvironment,
)
from app.scientific_analysis.registry import AlgorithmRegistry, input_snapshot_hash, parameter_hash
from app.scientific_analysis.runner import AlgorithmRunner
from app.scientific_analysis.coverage import assess_sample_coverage


class Sprint5AlgorithmRunnerTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            {"analyte": "Au", "unit": "ppm", "method_context_id": "m-icp", "comparability_group": None, "value_numeric": 0.84, "value_raw": "0.84", "result_status": "reported"},
            {"analyte": "Au", "unit": "ppm", "method_context_id": "m-icp", "comparability_group": None, "value_numeric": 1.16, "value_raw": "1.16", "result_status": "reported"},
            {"analyte": "Au", "unit": "ppm", "method_context_id": "m-icp", "comparability_group": None, "value_numeric": None, "value_raw": "<0.01", "result_status": "below_detection"},
            {"analyte": "Au", "unit": "ppm", "method_context_id": "m-icp", "comparability_group": None, "value_numeric": None, "value_raw": "ND", "result_status": "not_reported"},
            {"analyte": "Au", "unit": "ppb", "method_context_id": "m-xrf", "comparability_group": None, "value_numeric": 500, "value_raw": "500", "result_status": "reported"},
        ]
        self.parameters = {"analyte": "Au", "percentiles": [0.5]}
        self.snapshot_hash = input_snapshot_hash(self.records, "1.0.0")
        self.parameter_hash = parameter_hash(self.parameters)

    def _registry(self):
        registry = AlgorithmRegistry()
        definition = AlgorithmDefinition(
            algorithm_id="descriptive-statistics", name="Descriptive Statistics", domain="descriptive_statistics",
            purpose="Summarise numeric Canonical Assay projections without imputation",
            input_schema_id="laboratory-assay-records", output_schema_id="descriptive-statistics-result",
        )
        version = AlgorithmVersion(
            algorithm_id="descriptive-statistics", version="0.1.0", input_schema_version="1.0.0",
            output_schema_version="1.0.0", implementation_ref="local:descriptive_statistics",
            artifact_digest="sha256:synthetic-local-artifact", status="experimental", definition=definition,
        )
        registry.register(version, compute_descriptive_statistics)
        return registry

    def _request(self):
        return AnalysisRequest(
            interface_name="geonerva.scientific-analysis", interface_version="1.0.0",
            request_id="request-1", project_id="project-synthetic-1", purpose="descriptive synthetic QA",
            observation_set_id="set-1", algorithm_id="descriptive-statistics", algorithm_version="0.1.0",
            input_schema_id="laboratory-assay-records", input_schema_version="1.0.0",
            input_manifest=InputManifest(
                observation_set_id="set-1", observation_set_version=1,
                canonical_assays=[{"id": "assay-1", "version": 1}],
                laboratory_observations=[{"id": "obs-1", "version": 1}],
                method_context_ids=["m-icp", "m-xrf"], qaqc_evaluation_ids=["qaqc-1"],
                comparability_rule_set_version="1.0.0", input_schema_version="1.0.0",
                parameter_hash=self.parameter_hash, input_snapshot_hash=self.snapshot_hash,
            ),
            parameters=self.parameters, prerequisites=[], requested_by="synthetic-test",
        )

    def test_statistics_keep_units_and_methods_separate(self):
        result = compute_descriptive_statistics(self.records, self.parameters)
        self.assertEqual(len(result["groups"]), 2)
        icp = next(group for group in result["groups"] if group["unit"] == "ppm")
        self.assertEqual(icp["valid_numeric_count"], 2)
        self.assertEqual(icp["qualified_censored_count"], 1)
        self.assertEqual(icp["missing_count"], 1)
        self.assertTrue(result["qualified_values_excluded_from_numeric"])

    def test_runner_returns_reproducible_contract_result(self):
        runner = AlgorithmRunner(self._registry(), environment=RuntimeEnvironment(
            python_version="3.12", dependency_lock_hash="sha256:local", os_runtime="linux",
            numeric_precision_policy="decimal-input-float-output-v1", timezone="UTC",
            execution_service_version="local-phase-a-1", secret_names_present=[],
        ))
        result = runner.run(self._request(), self.records)
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.review_status, "unreviewed")
        self.assertFalse(result.human_review_required)
        self.assertIn("output_hash", result.output)
        self.assertEqual(result.provenance["input_manifest"]["observation_set_id"], "set-1")

    def test_runner_rejects_changed_snapshot(self):
        runner = AlgorithmRunner(self._registry(), environment=RuntimeEnvironment(
            python_version="3.12", dependency_lock_hash="sha256:local", os_runtime="linux",
            numeric_precision_policy="decimal-input-float-output-v1", timezone="UTC",
            execution_service_version="local-phase-a-1", secret_names_present=[],
        ))
        with self.assertRaises(ValueError):
            runner.run(self._request(), self.records + [{"analyte": "Au", "unit": "ppm", "value_raw": "1", "value_numeric": 1, "result_status": "reported"}])

    def test_registry_versions_are_immutable(self):
        registry = self._registry()
        with self.assertRaises(ValueError):
            registry.register(next(iter(registry._versions.values()))[0], compute_descriptive_statistics)

    def test_sample_coverage_is_conservative_and_not_a_geological_conclusion(self):
        assessment = assess_sample_coverage(
            [{"id": "s1", "has_coordinates": True, "domain": "north"}, {"id": "s2", "has_coordinates": False, "domain": "north"}],
            declared_domains={"north", "south"},
        )
        self.assertEqual(assessment.status, "partial")
        self.assertEqual(assessment.unlocated_count, 1)
        self.assertTrue(any("not a mineralization" in limitation for limitation in assessment.limitations))


if __name__ == "__main__":
    unittest.main()
