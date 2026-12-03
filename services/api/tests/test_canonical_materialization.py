"""
Real, runnable tests for Sprint 3 / Part 1 (Canonical Data Model &
Materialization). Same stdlib `unittest` approach as every prior part (no
pytest -- no network to install it in the build sandbox).

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import unittest

from app.canonical.censoring import classify_censoring_type
from app.canonical.engine import materialize
from app.canonical.types import ApprovedMapping


def m(source_field, canonical_field, unit=None):
    return ApprovedMapping(
        schema_mapping_result_id=f"smr-{source_field}",
        source_field=source_field, canonical_field=canonical_field, source_unit=unit,
    )


class CensoringTaxonomyTests(unittest.TestCase):
    def test_below_detection_from_less_than(self):
        self.assertEqual(classify_censoring_type("<0.01"), "below_detection")

    def test_above_detection_from_greater_than(self):
        self.assertEqual(classify_censoring_type(">50"), "above_detection")

    def test_bdl_is_below_detection(self):
        self.assertEqual(classify_censoring_type("BDL"), "below_detection")

    def test_nd_is_unknown_not_guessed(self):
        # The user's explicit instruction: don't classify ND by appearance alone.
        self.assertEqual(classify_censoring_type("ND"), "unknown")

    def test_bare_dash_is_unknown(self):
        self.assertEqual(classify_censoring_type("-"), "unknown")

    def test_plain_numeric_is_not_qualified(self):
        self.assertIsNone(classify_censoring_type("1.23"))

    def test_empty_is_not_qualified(self):
        self.assertIsNone(classify_censoring_type(""))


class AssayMaterializationTests(unittest.TestCase):
    def test_qualified_value_never_produces_a_number(self):
        rows = [{"Sample_ID": "S1", "Au": "<0.01"}]
        mappings = [m("Sample_ID", "sample_id"), m("Au", "assay.gold", unit="ppm")]
        result = materialize(rows, mappings)
        self.assertEqual(len(result.assay_results), 1)
        r = result.assay_results[0]
        self.assertEqual(r.value_raw, "<0.01")
        self.assertIsNone(r.value_numeric)
        self.assertTrue(r.is_qualified)
        self.assertEqual(r.censoring_type, "below_detection")

    def test_clean_numeric_value_is_preserved_both_ways(self):
        rows = [{"Sample_ID": "S1", "Au": "1.25"}]
        mappings = [m("Sample_ID", "sample_id"), m("Au", "assay.gold", unit="ppm")]
        result = materialize(rows, mappings)
        r = result.assay_results[0]
        self.assertEqual(r.value_raw, "1.25")
        self.assertEqual(r.value_numeric, 1.25)
        self.assertFalse(r.is_qualified)
        self.assertIsNone(r.censoring_type)

    def test_empty_assay_cell_materializes_nothing(self):
        rows = [{"Sample_ID": "S1", "Au": ""}]
        mappings = [m("Sample_ID", "sample_id"), m("Au", "assay.gold")]
        result = materialize(rows, mappings)
        self.assertEqual(len(result.assay_results), 0)

    def test_assay_without_sample_id_is_skipped_and_reported(self):
        rows = [{"Au": "1.2"}]
        mappings = [m("Au", "assay.gold")]  # no sample_id mapping at all
        result = materialize(rows, mappings)
        self.assertEqual(len(result.assay_results), 0)
        self.assertEqual(len(result.skipped_fields), 1)
        self.assertIn("Au", result.skipped_fields[0]["source_fields"])

    def test_only_approved_fields_are_materialized(self):
        # Engine has no concept of "pending"/"rejected" at all -- the caller
        # is responsible for filtering. This test documents that contract:
        # if a field's ApprovedMapping was never constructed, it simply
        # cannot appear in output.
        rows = [{"Sample_ID": "S1", "Au": "1.2", "Ag": "0.5"}]
        mappings = [m("Sample_ID", "sample_id"), m("Au", "assay.gold")]  # Ag NOT included
        result = materialize(rows, mappings)
        fields_seen = {r.canonical_field for r in result.assay_results}
        self.assertEqual(fields_seen, {"assay.gold"})


class DrillholeMaterializationTests(unittest.TestCase):
    def test_hole_deduplicated_across_interval_rows(self):
        rows = [
            {"Hole_ID": "DH01", "From": "0", "To": "5"},
            {"Hole_ID": "DH01", "From": "5", "To": "10"},
        ]
        mappings = [m("Hole_ID", "drillhole.hole_id"), m("From", "drillhole.from"), m("To", "drillhole.to")]
        result = materialize(rows, mappings)
        self.assertEqual(len(result.drillholes), 1)  # one hole, not two
        self.assertEqual(len(result.intervals), 2)  # both intervals kept

    def test_interval_depths_parsed_when_numeric(self):
        rows = [{"Hole_ID": "DH01", "From": "0", "To": "5"}]
        mappings = [m("Hole_ID", "drillhole.hole_id"), m("From", "drillhole.from"), m("To", "drillhole.to")]
        result = materialize(rows, mappings)
        self.assertEqual(result.intervals[0].from_depth, 0.0)
        self.assertEqual(result.intervals[0].to_depth, 5.0)

    def test_non_numeric_interval_depth_not_guessed(self):
        rows = [{"Hole_ID": "DH01", "From": "surface", "To": "5"}]
        mappings = [m("Hole_ID", "drillhole.hole_id"), m("From", "drillhole.from"), m("To", "drillhole.to")]
        result = materialize(rows, mappings)
        self.assertEqual(result.intervals[0].from_depth_raw, "surface")
        self.assertIsNone(result.intervals[0].from_depth)  # never coerced to a number


class CoordinateMaterializationTests(unittest.TestCase):
    def test_crs_missing_flagged_not_guessed(self):
        rows = [{"Sample_ID": "S1", "Latitude": "45.0", "Longitude": "50.0"}]
        mappings = [m("Sample_ID", "sample_id"), m("Latitude", "coordinate.latitude"), m("Longitude", "coordinate.longitude")]
        result = materialize(rows, mappings)
        self.assertEqual(len(result.coordinates), 1)
        self.assertEqual(result.coordinates[0].spatial_status, "crs_missing")
        self.assertIsNone(result.coordinates[0].crs_declared)

    def test_crs_present_recorded_verbatim(self):
        rows = [{"Sample_ID": "S1", "Latitude": "45.0", "Longitude": "50.0", "CRS": "EPSG:4326"}]
        mappings = [m("Sample_ID", "sample_id"), m("Latitude", "coordinate.latitude"), m("Longitude", "coordinate.longitude")]
        result = materialize(rows, mappings)
        self.assertEqual(result.coordinates[0].spatial_status, "complete")
        self.assertEqual(result.coordinates[0].crs_declared, "EPSG:4326")

    def test_coordinate_owner_is_drillhole_when_hole_context_present(self):
        rows = [{"Hole_ID": "DH01", "Latitude": "45.0", "Longitude": "50.0"}]
        mappings = [m("Hole_ID", "drillhole.hole_id"), m("Latitude", "coordinate.latitude"), m("Longitude", "coordinate.longitude")]
        result = materialize(rows, mappings)
        self.assertEqual(result.coordinates[0].owner_type, "drillhole")


class ProvenanceTests(unittest.TestCase):
    def test_every_materialized_row_carries_its_source_row_number(self):
        rows = [{"Sample_ID": "S1", "Au": "1.2"}, {"Sample_ID": "S2", "Au": "0.9"}]
        mappings = [m("Sample_ID", "sample_id"), m("Au", "assay.gold")]
        result = materialize(rows, mappings)
        self.assertEqual([s.source_row_number for s in result.samples], [1, 2])

    def test_source_dict_is_not_mutated(self):
        rows = [{"Sample_ID": "S1", "Au": "<0.01"}]
        original_copy = dict(rows[0])
        mappings = [m("Sample_ID", "sample_id"), m("Au", "assay.gold")]
        materialize(rows, mappings)
        self.assertEqual(rows[0], original_copy)  # untouched


if __name__ == "__main__":
    unittest.main()
