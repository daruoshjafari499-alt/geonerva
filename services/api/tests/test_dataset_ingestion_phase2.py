import unittest

from app.main import app
from app.routers.canonical import _extension


class DatasetIngestionPhase2Tests(unittest.TestCase):
    def test_materialization_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        self.assertIn("/api/v1/projects/{project_id}/datasets/{dataset_id}/status", paths)
        self.assertIn("/api/v1/projects/{project_id}/datasets/{dataset_id}/materialize", paths)

    def test_only_currently_supported_tabular_extensions_are_classified_for_materialization(self):
        self.assertEqual(_extension("assays.csv", "csv"), "csv")
        self.assertEqual(_extension("assays.xlsx", "xlsx"), "xlsx")
        self.assertEqual(_extension("assays.xls", "xls"), "xls")
        self.assertEqual(_extension("shape.kml", "kml"), "kml")

    def test_route_manifest_and_scope_remain_project_specific(self):
        self.assertTrue(all("{project_id}" in path for path in {route.path for route in app.routes if "datasets" in route.path and "api/v1/projects" in route.path}))


if __name__ == "__main__":
    unittest.main()
