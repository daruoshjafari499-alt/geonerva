"""
Real, runnable tests for the validation engine (Sprint 2 Part 2 directive
§17). Uses Python's stdlib `unittest` -- pytest could not be installed in
the build sandbox (no network egress), so this suite deliberately has zero
external dependencies beyond pandas/openpyxl, which are already required by
the engine itself.

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import unittest

import pandas as pd

from app.validation.data_quality_validator import validate_data_quality
from app.validation.domain.assay import validate_assay
from app.validation.domain.coordinate import validate_coordinates
from app.validation.domain.detection import detect_possible_type
from app.validation.domain.drillhole import validate_drillhole
from app.validation.file_validator import validate_file
from app.validation.structural_validator import parse_tabular_file, validate_structure


def codes(findings):
    return {f.rule_code for f in findings}


class FileValidationTests(unittest.TestCase):
    def test_empty_file(self):
        findings = validate_file(file_size=0, extension="csv", sha256_hash=None)
        self.assertIn("FILE_EMPTY", codes(findings))

    def test_unsupported_extension(self):
        findings = validate_file(file_size=100, extension="exe", sha256_hash=None)
        self.assertIn("UNSUPPORTED_FILE_TYPE", codes(findings))

    def test_supported_extension_clean(self):
        findings = validate_file(file_size=100, extension="csv", sha256_hash=None)
        self.assertEqual(codes(findings), set())

    def test_oversized_file_flagged_not_crashed(self):
        findings = validate_file(file_size=21 * 1024 * 1024, extension="csv", sha256_hash=None)
        self.assertIn("FILE_TOO_LARGE_FOR_SYNC_VALIDATION", codes(findings))


class StructuralValidationTests(unittest.TestCase):
    def test_malformed_csv_raises(self):
        # A binary blob is not valid CSV/text -- parse_tabular_file must
        # surface this as ValueError, never crash the process.
        with self.assertRaises(ValueError):
            parse_tabular_file(b"\x00\x01\x02\x03not,csv\x00", "csv")

    def test_duplicate_column_names(self):
        content = b"Sample_ID,Au,Au\nS1,1.2,3.4\n"
        df = parse_tabular_file(content, "csv")
        findings = validate_structure(df)
        self.assertIn("DUPLICATE_COLUMN_NAME", codes(findings))

    def test_empty_rows_detected(self):
        content = b"Sample_ID,Au\nS1,1.2\n,\n"
        df = parse_tabular_file(content, "csv")
        findings = validate_structure(df)
        self.assertIn("EMPTY_ROW", codes(findings))

    def test_clean_csv_no_structural_findings(self):
        content = b"Sample_ID,Au\nS1,1.2\nS2,0.9\n"
        df = parse_tabular_file(content, "csv")
        findings = validate_structure(df)
        self.assertEqual(codes(findings), set())


class DataQualityTests(unittest.TestCase):
    def test_null_values_detected(self):
        df = pd.DataFrame({"Sample_ID": ["S1", "S2"], "Au": ["1.2", ""]})
        findings = validate_data_quality(df)
        self.assertIn("NULL_VALUES_PRESENT", codes(findings))

    def test_duplicate_rows_detected(self):
        df = pd.DataFrame({"Sample_ID": ["S1", "S1"], "Au": ["1.2", "1.2"]})
        findings = validate_data_quality(df)
        self.assertIn("DUPLICATE_ROW", codes(findings))

    def test_clean_data_no_findings(self):
        df = pd.DataFrame({"Sample_ID": ["S1", "S2"], "Au": ["1.2", "0.9"]})
        findings = validate_data_quality(df)
        self.assertEqual(codes(findings), set())


class DetectionTests(unittest.TestCase):
    def test_assay_like_columns_detected(self):
        df = pd.DataFrame({"Sample_ID": ["S1"], "Au": ["1.2"], "Ag": ["0.5"]})
        possible_type, matches = detect_possible_type(df)
        self.assertEqual(possible_type, "assay")

    def test_drillhole_like_columns_detected(self):
        df = pd.DataFrame({"Hole_ID": ["DH01"], "From": ["0"], "To": ["10"], "Lithology": ["basalt"]})
        possible_type, matches = detect_possible_type(df)
        self.assertEqual(possible_type, "drillhole")

    def test_ambiguous_columns_detected_as_neither(self):
        df = pd.DataFrame({"Name": ["a"], "Value": ["1"]})
        possible_type, matches = detect_possible_type(df)
        self.assertIsNone(possible_type)


class AssayValidationTests(unittest.TestCase):
    def test_valid_assay_dataset_no_value_findings(self):
        df = pd.DataFrame({"Sample_ID": ["S1", "S2"], "Au": ["1.2", "0.9"]})
        findings = validate_assay(df)
        self.assertEqual(codes(findings) & {"NON_NUMERIC_ASSAY_VALUE", "MISSING_SAMPLE_ID", "DUPLICATE_SAMPLE_ID"}, set())

    def test_duplicate_sample_id(self):
        df = pd.DataFrame({"Sample_ID": ["S1", "S1"], "Au": ["1.2", "0.9"]})
        findings = validate_assay(df)
        self.assertIn("DUPLICATE_SAMPLE_ID", codes(findings))

    def test_missing_sample_id_column(self):
        df = pd.DataFrame({"Au": ["1.2"], "Ag": ["0.5"]})
        findings = validate_assay(df)
        self.assertIn("MISSING_SAMPLE_ID", codes(findings))

    def test_non_numeric_assay_value(self):
        df = pd.DataFrame({"Sample_ID": ["S1"], "Au": ["oops"]})
        findings = validate_assay(df)
        self.assertIn("NON_NUMERIC_ASSAY_VALUE", codes(findings))

    def test_qualified_value_preserved_not_converted(self):
        df = pd.DataFrame({"Sample_ID": ["S1"], "Au": ["<0.01"]})
        findings = validate_assay(df)
        qualified = [f for f in findings if f.rule_code == "QUALIFIED_ASSAY_VALUE"]
        self.assertEqual(len(qualified), 1)
        # The critical assertion: the original text is preserved verbatim,
        # never converted to 0.01 or 0 (directive §7).
        self.assertEqual(qualified[0].value_reference, "<0.01")

    def test_bdl_token_recognized_as_qualified(self):
        df = pd.DataFrame({"Sample_ID": ["S1"], "Au": ["BDL"]})
        findings = validate_assay(df)
        self.assertIn("QUALIFIED_ASSAY_VALUE", codes(findings))
        self.assertNotIn("NON_NUMERIC_ASSAY_VALUE", codes(findings))


class CoordinateValidationTests(unittest.TestCase):
    def test_invalid_latitude(self):
        df = pd.DataFrame({"Latitude": ["95.0"], "Longitude": ["50.0"], "CRS": ["EPSG:4326"]})
        findings = validate_coordinates(df)
        self.assertIn("INVALID_LATITUDE", codes(findings))

    def test_invalid_longitude(self):
        df = pd.DataFrame({"Latitude": ["45.0"], "Longitude": ["200.0"], "CRS": ["EPSG:4326"]})
        findings = validate_coordinates(df)
        self.assertIn("INVALID_LONGITUDE", codes(findings))

    def test_missing_crs_flagged(self):
        df = pd.DataFrame({"Latitude": ["45.0"], "Longitude": ["50.0"]})
        findings = validate_coordinates(df)
        self.assertIn("CRS_NOT_DECLARED", codes(findings))

    def test_valid_coordinates_with_crs_no_error(self):
        df = pd.DataFrame({"Latitude": ["45.0"], "Longitude": ["50.0"], "CRS": ["EPSG:4326"]})
        findings = validate_coordinates(df)
        self.assertEqual(codes(findings) & {"INVALID_LATITUDE", "INVALID_LONGITUDE", "CRS_NOT_DECLARED"}, set())


class DrillholeValidationTests(unittest.TestCase):
    def test_from_greater_than_to(self):
        df = pd.DataFrame({"Hole_ID": ["DH01"], "From": ["10"], "To": ["5"]})
        findings = validate_drillhole(df)
        self.assertIn("DRILL_FROM_GREATER_THAN_TO", codes(findings))

    def test_missing_hole_id_column(self):
        df = pd.DataFrame({"From": ["0"], "To": ["10"]})
        findings = validate_drillhole(df)
        self.assertIn("MISSING_HOLE_ID", codes(findings))

    def test_non_numeric_interval(self):
        df = pd.DataFrame({"Hole_ID": ["DH01"], "From": ["abc"], "To": ["10"]})
        findings = validate_drillhole(df)
        self.assertIn("NON_NUMERIC_INTERVAL", codes(findings))

    def test_valid_intervals_no_findings(self):
        df = pd.DataFrame({"Hole_ID": ["DH01", "DH01"], "From": ["0", "5"], "To": ["5", "10"]})
        findings = validate_drillhole(df)
        self.assertEqual(codes(findings), set())

    def test_overlapping_intervals_detected(self):
        df = pd.DataFrame({"Hole_ID": ["DH01", "DH01"], "From": ["0", "3"], "To": ["5", "8"]})
        findings = validate_drillhole(df)
        self.assertIn("OVERLAPPING_INTERVAL", codes(findings))


if __name__ == "__main__":
    unittest.main()
