"""
Real, runnable tests for the schema mapping engine (Sprint 2 Part 3
directive §20). Same rationale as test_validation_engine.py: stdlib
`unittest`, no pytest (no network to install it in the build sandbox).

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import unittest

from app.mapping.engine import _suggest_for_column, suggest_mappings


def by_field(suggestions, field):
    return next(s for s in suggestions if s.source_field == field)


class AliasMappingTests(unittest.TestCase):
    def test_sample_id_variants(self):
        for variant in ["Sample_ID", "SampleID", "Sample No", "Sample_Number"]:
            s = _suggest_for_column(variant, possible_type=None)
            self.assertEqual(s.canonical_field, "sample_id", msg=variant)
            self.assertEqual(s.confidence, "high", msg=variant)

    def test_au_ppm_maps_to_gold_with_unit(self):
        s = _suggest_for_column("Au_ppm", possible_type=None)
        self.assertEqual(s.canonical_field, "assay.gold")
        self.assertEqual(s.source_unit, "ppm")

    def test_gold_ppm_maps_to_gold(self):
        s = _suggest_for_column("Gold ppm", possible_type=None)
        self.assertEqual(s.canonical_field, "assay.gold")

    def test_hole_id_variants(self):
        for variant in ["Hole_ID", "HoleID", "Hole Number"]:
            s = _suggest_for_column(variant, possible_type=None)
            self.assertEqual(s.canonical_field, "drillhole.hole_id", msg=variant)

    def test_from_to_bare(self):
        s_from = _suggest_for_column("From", possible_type=None)
        s_to = _suggest_for_column("To", possible_type=None)
        self.assertEqual(s_from.canonical_field, "drillhole.from")
        self.assertEqual(s_to.canonical_field, "drillhole.to")


class AmbiguityTests(unittest.TestCase):
    def test_bare_xyz_are_needs_review_no_canonical_field(self):
        for token in ["X", "Y", "Z"]:
            s = _suggest_for_column(token, possible_type=None)
            self.assertIsNone(s.canonical_field, msg=token)
            self.assertEqual(s.confidence, "low", msg=token)
            self.assertIn("ambiguous", s.reason.lower(), msg=token)

    def test_depth_is_ambiguous(self):
        s = _suggest_for_column("Depth", possible_type=None)
        self.assertIsNone(s.canonical_field)
        self.assertIn("ambiguous", s.reason.lower())

    def test_value_gets_no_scientific_mapping(self):
        s = _suggest_for_column("Value", possible_type=None)
        self.assertIsNone(s.canonical_field)

    def test_unrecognized_field_is_unresolved_not_guessed(self):
        s = _suggest_for_column("Random_Column_47", possible_type=None)
        self.assertIsNone(s.canonical_field)
        self.assertEqual(s.mapping_method, "unresolved")


class UnitHandlingTests(unittest.TestCase):
    def test_au_ppm_identifies_unit(self):
        s = _suggest_for_column("Au_ppm", possible_type=None)
        self.assertEqual(s.source_unit, "ppm")

    def test_au_ppm_parenthesized_identifies_unit(self):
        s = _suggest_for_column("Au (ppm)", possible_type=None)
        self.assertEqual(s.source_unit, "ppm")

    def test_bare_au_does_not_claim_a_unit(self):
        s = _suggest_for_column("Au", possible_type=None)
        self.assertIsNone(s.source_unit)
        self.assertNotEqual(s.canonical_unit, "ppm")  # never silently assumed


class PreservationTests(unittest.TestCase):
    def test_source_field_name_is_preserved_verbatim(self):
        original = " Sample_ID "
        s = _suggest_for_column(original, possible_type=None)
        self.assertEqual(s.source_field, original)  # untouched, not normalized in the output


class ContextTests(unittest.TestCase):
    def test_drillhole_context_boosts_from_to_confidence(self):
        columns = ["Hole_ID", "From", "To", "Lithology"]
        suggestions = suggest_mappings(columns)
        self.assertEqual(by_field(suggestions, "From").confidence, "high")
        self.assertEqual(by_field(suggestions, "To").confidence, "high")

    def test_no_context_from_alone_stays_medium(self):
        # "From" without "To" or Hole_ID doesn't meet Part 2's own
        # >=2-indicator threshold for drillhole detection, so no boost.
        suggestions = suggest_mappings(["From", "Notes", "Comment"])
        self.assertEqual(by_field(suggestions, "From").confidence, "medium")

    def test_assay_context_boosts_bare_element_confidence(self):
        columns = ["Sample_ID", "Au", "Ag", "Cu"]
        suggestions = suggest_mappings(columns)
        self.assertEqual(by_field(suggestions, "Au").confidence, "high")

    def test_isolated_bare_element_stays_medium(self):
        suggestions = suggest_mappings(["Au", "Notes"])
        self.assertEqual(by_field(suggestions, "Au").confidence, "medium")


if __name__ == "__main__":
    unittest.main()
