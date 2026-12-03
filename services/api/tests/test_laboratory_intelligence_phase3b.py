import unittest
from decimal import Decimal

from app.laboratory.intelligence import assess_comparability_payload, assess_readiness_payload, evaluate_qaqc_payload
from app.main import app


TERM = {"id": "ppm", "label": "ppm", "vocabulary_version": "1.0.0"}


class LaboratoryIntelligencePhase3BTests(unittest.TestCase):
    def test_qaqc_crm_uses_explicit_rule_and_returns_metrics(self):
        result = evaluate_qaqc_payload({
            "control": {
                "qaqc_control_id": "c1", "project_id": "p1", "observation_set_id": "s1",
                "control_type": "reference_material", "analyte": TERM,
                "observed_value_numeric": "10", "observed_unit": TERM,
                "reference_value_numeric": "10.5", "reference_unit": TERM,
                "reference_source": "synthetic CRM certificate",
            },
            "rule_set": {
                "rule_set_id": "qaqc", "version": "1.0.0", "purpose": "batch_review",
                "source": "synthetic policy", "rationale": "test only", "crm_tolerance_absolute": "1",
            },
        })
        self.assertEqual(result.result_classification, "pass")
        self.assertIn("absolute_deviation", result.measured_metrics)

    def test_comparability_without_explicit_method_rule_is_not_assessed(self):
        context = {
            "method_context_id": "m1", "version": 1,
            "analytical_method": {"id": "same", "label": "Same", "vocabulary_version": "1.0.0"},
        }
        result = assess_comparability_payload("p1", {
            "analyte": {"id": "au", "label": "Au", "vocabulary_version": "1.0.0"},
            "left_context": context, "right_context": {**context, "method_context_id": "m2"},
            "left_unit": TERM, "right_unit": TERM,
            "rule_set": {
                "rule_set_id": "cmp", "version": "1.0.0", "source": "synthetic policy",
                "rationale": "no implicit equivalence", "required_factors": [],
            },
        })
        self.assertEqual(result.decision, "not_assessed")
        self.assertIn("no explicit method comparability rule", result.reason)

    def test_readiness_blocked_is_engine_output(self):
        result = assess_readiness_payload({"input_data": {
            "project_id": "p1", "observation_set_id": "s1", "algorithm_id": "descriptive.v1",
            "has_canonical_assays": False, "mapping_materialization_valid": False,
            "has_method_context": False, "method_performance_status": "missing",
            "unit_consistency": "not_assessed", "sample_information_status": "not_assessed",
        }})
        self.assertEqual(result.status, "blocked")
        self.assertTrue(result.reasons)

    def test_new_intelligence_routes_are_project_scoped(self):
        paths = {route.path for route in app.routes if "/laboratory" in route.path}
        self.assertIn("/api/v1/projects/{project_id}/laboratory/observation-sets/{observation_set_id}/qaqc/evaluate", paths)
        self.assertIn("/api/v1/projects/{project_id}/laboratory/comparability/assessments", paths)
        self.assertIn("/api/v1/projects/{project_id}/laboratory/observation-sets/{observation_set_id}/readiness/evaluate", paths)
        self.assertTrue(all("{project_id}" in path for path in paths))


if __name__ == "__main__":
    unittest.main()
