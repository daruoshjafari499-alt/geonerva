"""
Real, runnable tests for Sprint 3 / Part 4 (GIS Project Intelligence
Foundation). Same stdlib `unittest` approach as every prior part.

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import unittest

from app.gis.crs import parse_srid
from app.gis.geojson import NotSpatializedError, feature_collection, point_to_geojson_feature
from app.gis.spatialize import spatialize_coordinate
from app.gis.types import SpatializationResult


class CRSParsingTests(unittest.TestCase):
    def test_standard_epsg_format(self):
        self.assertEqual(parse_srid("EPSG:4326"), 4326)

    def test_lowercase_and_spacing_variants(self):
        self.assertEqual(parse_srid("epsg: 4326"), 4326)
        self.assertEqual(parse_srid("EPSG 4326"), 4326)
        self.assertEqual(parse_srid("  epsg:32639  "), 32639)

    def test_none_is_none(self):
        self.assertIsNone(parse_srid(None))

    def test_empty_string_is_none(self):
        self.assertIsNone(parse_srid(""))

    def test_bare_number_is_not_accepted(self):
        # A number with no "EPSG" prefix is not an unambiguous declaration.
        self.assertIsNone(parse_srid("4326"))

    def test_name_without_code_is_not_guessed(self):
        # "WGS84" is a recognizable name but has no explicit numeric code
        # here -- must not be silently mapped to 4326.
        self.assertIsNone(parse_srid("WGS84"))

    def test_free_text_is_none(self):
        self.assertIsNone(parse_srid("local grid, unknown"))


class SpatializeGeographicTests(unittest.TestCase):
    def test_valid_lat_lon_with_crs_is_complete(self):
        result = spatialize_coordinate(
            latitude_raw="45.0", longitude_raw="50.0", easting_raw=None, northing_raw=None, crs_declared="EPSG:4326",
        )
        self.assertEqual(result.status, "complete")
        self.assertEqual(result.srid, 4326)
        self.assertEqual(result.coordinate_basis, "geographic")
        self.assertEqual(result.latitude_or_northing, 45.0)
        self.assertEqual(result.longitude_or_easting, 50.0)

    def test_missing_crs_is_crs_missing_not_guessed(self):
        result = spatialize_coordinate(
            latitude_raw="45.0", longitude_raw="50.0", easting_raw=None, northing_raw=None, crs_declared=None,
        )
        self.assertEqual(result.status, "crs_missing")
        self.assertIsNone(result.srid)

    def test_invalid_latitude_range(self):
        result = spatialize_coordinate(
            latitude_raw="95.0", longitude_raw="50.0", easting_raw=None, northing_raw=None, crs_declared="EPSG:4326",
        )
        self.assertEqual(result.status, "invalid")

    def test_invalid_longitude_range(self):
        result = spatialize_coordinate(
            latitude_raw="45.0", longitude_raw="200.0", easting_raw=None, northing_raw=None, crs_declared="EPSG:4326",
        )
        self.assertEqual(result.status, "invalid")

    def test_non_numeric_latitude(self):
        result = spatialize_coordinate(
            latitude_raw="north", longitude_raw="50.0", easting_raw=None, northing_raw=None, crs_declared="EPSG:4326",
        )
        self.assertEqual(result.status, "invalid")


class SpatializeProjectedTests(unittest.TestCase):
    def test_valid_easting_northing_with_crs_is_complete(self):
        result = spatialize_coordinate(
            latitude_raw=None, longitude_raw=None, easting_raw="500000", northing_raw="4649776", crs_declared="EPSG:32639",
        )
        self.assertEqual(result.status, "complete")
        self.assertEqual(result.coordinate_basis, "projected")
        self.assertEqual(result.srid, 32639)

    def test_projected_without_crs_is_crs_missing(self):
        result = spatialize_coordinate(
            latitude_raw=None, longitude_raw=None, easting_raw="500000", northing_raw="4649776", crs_declared=None,
        )
        self.assertEqual(result.status, "crs_missing")


class SpatializeAmbiguityTests(unittest.TestCase):
    def test_both_pairs_present_is_ambiguous_not_guessed(self):
        # Directive §4: geographic and projected must never be combined --
        # and when both are present, the engine does not pick one for you.
        result = spatialize_coordinate(
            latitude_raw="45.0", longitude_raw="50.0", easting_raw="500000", northing_raw="4649776",
            crs_declared="EPSG:4326",
        )
        self.assertEqual(result.status, "ambiguous")
        self.assertIsNone(result.srid)

    def test_neither_pair_present_is_invalid(self):
        result = spatialize_coordinate(
            latitude_raw=None, longitude_raw=None, easting_raw=None, northing_raw=None, crs_declared="EPSG:4326",
        )
        self.assertEqual(result.status, "invalid")

    def test_partial_geographic_pair_is_invalid(self):
        # Latitude alone, no longitude -- not a usable pair.
        result = spatialize_coordinate(
            latitude_raw="45.0", longitude_raw=None, easting_raw=None, northing_raw=None, crs_declared="EPSG:4326",
        )
        self.assertEqual(result.status, "invalid")


class GeoJSONConversionTests(unittest.TestCase):
    def test_complete_result_converts_to_point_feature(self):
        result = SpatializationResult(
            status="complete", srid=4326, longitude_or_easting=50.0, latitude_or_northing=45.0,
            coordinate_basis="geographic",
        )
        feature = point_to_geojson_feature(result, properties={"sample_id": "S1"})
        self.assertEqual(feature["type"], "Feature")
        self.assertEqual(feature["geometry"]["type"], "Point")
        self.assertEqual(feature["geometry"]["coordinates"], [50.0, 45.0])
        self.assertEqual(feature["properties"]["sample_id"], "S1")
        self.assertEqual(feature["properties"]["srid"], 4326)

    def test_non_complete_result_raises_not_converted_silently(self):
        result = SpatializationResult(status="crs_missing", reason="no CRS")
        with self.assertRaises(NotSpatializedError):
            point_to_geojson_feature(result)

    def test_feature_collection_wraps_features(self):
        f1 = point_to_geojson_feature(SpatializationResult(status="complete", srid=4326, longitude_or_easting=1, latitude_or_northing=2, coordinate_basis="geographic"))
        f2 = point_to_geojson_feature(SpatializationResult(status="complete", srid=4326, longitude_or_easting=3, latitude_or_northing=4, coordinate_basis="geographic"))
        fc = feature_collection([f1, f2])
        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertEqual(len(fc["features"]), 2)


class SpatialObjectTaxonomyTests(unittest.TestCase):
    def test_taxonomy_matches_expected_types(self):
        from app.gis.types import SPATIAL_OBJECT_TYPES
        self.assertIn("sample_location", SPATIAL_OBJECT_TYPES)
        self.assertIn("drillhole_collar", SPATIAL_OBJECT_TYPES)
        self.assertIn("target_area", SPATIAL_OBJECT_TYPES)
        self.assertNotIn("resource_block", SPATIAL_OBJECT_TYPES)  # out of scope, must not exist


if __name__ == "__main__":
    unittest.main()
