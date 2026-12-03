import unittest
from pathlib import Path

from app.main import app
from app.scientific_analysis.defaults import build_default_registry
from app.scientific_analysis.registry import input_snapshot_hash, parameter_hash


class Section4ScientificAnalysisTests(unittest.TestCase):
    def test_registry_exposes_only_descriptive_statistics_v010(self):
        versions = build_default_registry().list_versions()
        self.assertEqual([(item.algorithm_id, item.version) for item in versions], [("descriptive-statistics", "0.1.0")])
        self.assertEqual(versions[0].definition.output_schema_id, "descriptive-statistics-result")

    def test_workspace_discovery_and_history_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        self.assertIn("/api/v1/projects/{project_id}/scientific/algorithms", paths)
        self.assertIn("/api/v1/projects/{project_id}/scientific/analysis-requests", paths)
        self.assertIn("/api/v1/projects/{project_id}/scientific/executions", paths)

    def test_scientific_workspace_route_is_in_manifest_contract(self):
        manifest_path = Path(__file__).resolve().parents[3] / "apps" / "web" / "public" / "manus-routes.json"
        with manifest_path.open(encoding="utf-8") as handle:
            manifest = handle.read()
        self.assertIn("/projects/:projectId/scientific-analysis", manifest)

    def test_input_hash_is_order_independent_but_content_sensitive(self):
        first = [{"analyte": "Au", "value_raw": "<0.01", "value_numeric": None, "unit": "ppm"}, {"analyte": "Cu", "value_raw": "2.0", "value_numeric": 2, "unit": "ppm"}]
        reordered = list(reversed(first))
        changed = [*first[:-1], {**first[-1], "value_raw": "2.1", "value_numeric": 2.1}]
        self.assertEqual(input_snapshot_hash(first, "1.0.0"), input_snapshot_hash(reordered, "1.0.0"))
        self.assertNotEqual(input_snapshot_hash(first, "1.0.0"), input_snapshot_hash(changed, "1.0.0"))

    def test_parameter_hash_changes_and_null_is_not_zero(self):
        self.assertNotEqual(parameter_hash({"analyte": "Au"}), parameter_hash({"analyte": "Cu"}))
        self.assertNotEqual(input_snapshot_hash([{"value_raw": None, "value_numeric": None}], "1.0.0"), input_snapshot_hash([{"value_raw": "0", "value_numeric": 0}], "1.0.0"))


if __name__ == "__main__":
    unittest.main()
