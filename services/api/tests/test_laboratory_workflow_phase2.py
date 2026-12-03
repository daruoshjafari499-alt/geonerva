import unittest

from pydantic import ValidationError

from app.laboratory.api_models import ObservationCreateRequest, ProcessTestCreateRequest
from app.main import app


class LaboratoryWorkflowPhase2Tests(unittest.TestCase):
    def test_project_scoped_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        self.assertIn("/api/v1/projects/{project_id}/laboratory/overview", paths)
        self.assertIn("/api/v1/projects/{project_id}/laboratory/observation-sets", paths)
        self.assertIn("/api/v1/projects/{project_id}/laboratory/observation-sets/{observation_set_id}/observations", paths)
        self.assertIn("/api/v1/projects/{project_id}/laboratory/method-contexts", paths)
        self.assertIn("/api/v1/projects/{project_id}/laboratory/process-tests", paths)

    def test_observation_requires_explicit_result_status(self):
        with self.assertRaises(ValidationError):
            ObservationCreateRequest(canonical_sample_id="s", canonical_assay_result_id="a")

    def test_process_test_is_independent_from_assay_result_contract(self):
        request = ProcessTestCreateRequest(
            observation_set_id="set-1", canonical_sample_id="sample-1",
            test_type={"id": "flotation", "label": "Flotation", "vocabulary_version": "1.0.0"},
            outputs={"recovery": "<50"},
        )
        self.assertEqual(request.test_type.id, "flotation")
        self.assertEqual(request.outputs["recovery"], "<50")

    def test_all_laboratory_routes_are_project_scoped(self):
        paths = {route.path for route in app.routes if "/laboratory" in route.path}
        self.assertTrue(paths)
        self.assertTrue(all("{project_id}" in path for path in paths))


if __name__ == "__main__":
    unittest.main()
