import unittest
from datetime import datetime, timezone
from decimal import Decimal

from pydantic import ValidationError

from app.laboratory.models import (
    AnalyteMethodPerformance,
    CanonicalAssayProjection,
    ControlledTerm,
    LaboratoryObservation,
    MethodContext,
    ProcessTestObservation,
    QAQCControl,
    QAQCEvaluation,
    Provenance,
)
from app.laboratory.validators import (
    validate_observation_anchor,
    validate_project_ids,
    validate_qualified_value,
    validate_qaqc_scope,
)


class Sprint5ContractTests(unittest.TestCase):
    def _observation(self):
        return LaboratoryObservation(
            observation_id="obs-1", observation_set_id="set-1", project_id="project-1",
            canonical_sample_id="sample-1", canonical_assay_result_id="assay-1",
            laboratory_result_status="reported", provenance=Provenance(
                dataset_id="dataset-1", canonical_materialization_run_id="run-1", synthetic=True
            ), created_at=datetime.now(timezone.utc), interpretation_readiness="not_assessed",
        )

    def test_observation_does_not_duplicate_canonical_result_fields(self):
        fields = set(LaboratoryObservation.model_fields)
        self.assertTrue({"canonical_sample_id", "canonical_assay_result_id"}.issubset(fields))
        self.assertTrue({"analyte", "value_raw", "value_numeric", "unit", "qualifier"}.isdisjoint(fields))

    def test_canonical_anchor_and_cross_project_validation(self):
        observation = self._observation()
        validate_observation_anchor(
            observation, canonical_sample_project_id="project-1", canonical_assay_project_id="project-1",
            canonical_assay_id="assay-1", canonical_sample_id="sample-1",
        )
        with self.assertRaises(ValueError):
            validate_observation_anchor(
                observation, canonical_sample_project_id="project-1", canonical_assay_project_id="project-2",
                canonical_assay_id="assay-1", canonical_sample_id="sample-1",
            )

    def test_qualified_values_never_become_numeric(self):
        for raw in ("BDL", "ND", "<0.01", ">10000", "Missing", "Not Reported"):
            with self.assertRaises(ValueError):
                validate_qualified_value(raw, Decimal("1"), "qualified")
        validate_qualified_value("<0.01", None, "below_detection")

    def test_method_performance_is_analyte_specific_and_range_checked(self):
        term = ControlledTerm(id="Au", label="Gold", vocabulary_version="1.0.0")
        with self.assertRaises(ValidationError):
            AnalyteMethodPerformance(
                performance_id="perf-1", analyte=term, method_context_id="method-1",
                unit=ControlledTerm(id="ppm", label="ppm", vocabulary_version="1.0.0"),
                measurement_range_min=Decimal("10"), measurement_range_max=Decimal("1"),
            )

    def test_qaqc_relationship_and_impact_scope(self):
        control = QAQCControl(
            qaqc_control_id="q-1", project_id="project-1", observation_set_id="set-1",
            control_type="duplicate", parent_canonical_sample_id="sample-1",
            duplicate_canonical_sample_id="sample-2", observed_value_raw="0.4",
        )
        validate_qaqc_scope(control, "sample_set", ["sample-1", "sample-2"])
        with self.assertRaises(ValueError):
            validate_qaqc_scope(control, "sample_set", [])

    def test_qaqc_standard_requires_reference_source(self):
        with self.assertRaises(ValidationError):
            QAQCControl(
                qaqc_control_id="q-1", project_id="project-1", observation_set_id="set-1",
                control_type="standard", reference_value_raw="1.0",
            )

    def test_process_test_uses_canonical_sample_and_multidimensional_output_later(self):
        process = ProcessTestObservation(
            process_observation_id="proc-1", project_id="project-1", observation_set_id="set-1",
            canonical_sample_id="sample-1", test_type=ControlledTerm(
                id="flotation", label="Flotation Test", vocabulary_version="1.0.0"
            ), conditions={"pH": 8.5}, provenance=Provenance(
                dataset_id="dataset-1", canonical_materialization_run_id="run-1", synthetic=True
            ),
        )
        self.assertEqual(process.canonical_sample_id, "sample-1")

    def test_project_scope_rejects_mixed_projects(self):
        with self.assertRaises(ValueError):
            validate_project_ids(["project-1", "project-2"])


if __name__ == "__main__":
    unittest.main()
