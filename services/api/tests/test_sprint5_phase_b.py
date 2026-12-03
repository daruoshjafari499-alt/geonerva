import unittest
from decimal import Decimal

from app.laboratory.models import ControlledTerm, MethodContext, AnalyteMethodPerformance, QAQCControl
from app.scientific_rules.comparability_engine import assess_method_comparability
from app.scientific_rules.models import ComparabilityRuleSet, QAQCRuleSet, ScientificReadinessInput, UnitConversionRule
from app.scientific_rules.qaqc_engine import evaluate_batch, evaluate_blank, evaluate_crm, evaluate_duplicate, evaluate_replicates
from app.scientific_rules.readiness import assess_scientific_readiness
from app.scientific_rules.registry import RuleSetRegistry
from app.scientific_rules.statistics_integration import prepare_statistics_input
from app.scientific_rules.unit_normalization import normalize_unit


class PhaseBTests(unittest.TestCase):
    def setUp(self):
        self.au = ControlledTerm(id="Au", label="Gold", vocabulary_version="1.0.0")
        self.ppm = ControlledTerm(id="ppm", label="ppm", vocabulary_version="1.0.0")
        self.method = ControlledTerm(id="ICP-MS", label="ICP-MS", vocabulary_version="1.0.0")
        self.rule = QAQCRuleSet(
            rule_set_id="qaqc-syn", version="1.0.0", purpose="batch_review", source="synthetic-test",
            rationale="explicit synthetic parameters only", crm_tolerance_absolute=Decimal("0.10"),
            blank_threshold_multiplier=Decimal("1"), duplicate_rpd_max=Decimal("20"),
            replicate_cv_max_percent=Decimal("10"), minimum_replicates=3, required_control_types=["standard", "blank"],
        )

    def control(self, kind, **kwargs):
        return QAQCControl(qaqc_control_id=f"{kind}-1", project_id="p1", observation_set_id="set1", control_type=kind, analyte=self.au, provenance={"synthetic": True}, **kwargs)

    def test_crm_pass(self):
        result = evaluate_crm(self.control("standard", observed_value_numeric=Decimal("1.04"), observed_unit=self.ppm, reference_value_numeric=Decimal("1.00"), reference_unit=self.ppm, reference_source="CRM-SYN"), self.rule)
        self.assertEqual(result.result_classification, "pass")
        self.assertEqual(result.metrics["deviation"], Decimal("0.04"))

    def test_crm_fail(self):
        result = evaluate_crm(self.control("standard", observed_value_numeric=Decimal("1.20"), observed_unit=self.ppm, reference_value_numeric=Decimal("1.00"), reference_unit=self.ppm, reference_source="CRM-SYN"), self.rule)
        self.assertEqual(result.result_classification, "fail")

    def test_crm_insufficient_without_reference_or_tolerance(self):
        no_tolerance = self.rule.model_copy(update={"crm_tolerance_absolute": None})
        result = evaluate_crm(self.control("standard", observed_value_numeric=Decimal("1.0"), observed_unit=self.ppm, reference_source="CRM-SYN"), no_tolerance)
        self.assertEqual(result.result_classification, "insufficient_data")
        self.assertIn("certified reference value", result.missing_information)

    def test_crm_unit_mismatch_is_not_assessed(self):
        ppb = ControlledTerm(id="ppb", label="ppb", vocabulary_version="1.0.0")
        result = evaluate_crm(self.control("standard", observed_value_numeric=Decimal("1"), observed_unit=self.ppm, reference_value_numeric=Decimal("1000"), reference_unit=ppb, reference_source="CRM-SYN"), self.rule)
        self.assertEqual(result.result_classification, "not_assessed")

    def test_blank_below_dl_passes_using_explicit_rule(self):
        result = evaluate_blank(self.control("blank", observed_value_numeric=Decimal("0.005"), observed_unit=self.ppm), self.rule, detection_limit=Decimal("0.01"))
        self.assertEqual(result.result_classification, "pass")

    def test_blank_above_dl_is_warning_not_contamination_fact(self):
        result = evaluate_blank(self.control("blank", observed_value_numeric=Decimal("0.02"), observed_unit=self.ppm), self.rule, detection_limit=Decimal("0.01"))
        self.assertEqual(result.result_classification, "warning")
        self.assertIn("not by itself proof", result.scientific_limitations[0])

    def test_blank_missing_dl_is_insufficient(self):
        result = evaluate_blank(self.control("blank", observed_value_numeric=Decimal("0.02"), observed_unit=self.ppm), self.rule, detection_limit=None)
        self.assertEqual(result.result_classification, "insufficient_data")

    def test_duplicate_pass_and_fail_are_parameter_driven(self):
        control = self.control("duplicate", parent_canonical_sample_id="s1", duplicate_canonical_sample_id="s2")
        good = evaluate_duplicate(control, self.rule, parent_value=Decimal("100"), duplicate_value=Decimal("105"), parent_unit="ppm", duplicate_unit="ppm")
        bad = evaluate_duplicate(control, self.rule, parent_value=Decimal("100"), duplicate_value=Decimal("150"), parent_unit="ppm", duplicate_unit="ppm")
        self.assertEqual(good.result_classification, "pass")
        self.assertEqual(bad.result_classification, "fail")

    def test_duplicate_near_dl_is_insufficient(self):
        control = self.control("duplicate", parent_canonical_sample_id="s1", duplicate_canonical_sample_id="s2")
        result = evaluate_duplicate(control, self.rule, parent_value=Decimal("0.01"), duplicate_value=Decimal("0.02"), parent_unit="ppm", duplicate_unit="ppm", near_detection_limit=True)
        self.assertEqual(result.result_classification, "insufficient_data")

    def test_replicates_pass_fail_and_insufficient(self):
        control = self.control("replicate", canonical_sample_id="s1", parent_canonical_sample_id="s1", duplicate_canonical_sample_id="s1-rep")
        self.assertEqual(evaluate_replicates(control, self.rule, [Decimal("10"), Decimal("10.2"), Decimal("9.9")]).result_classification, "pass")
        self.assertEqual(evaluate_replicates(control, self.rule, [Decimal("10"), Decimal("20"), Decimal("5")]).result_classification, "fail")
        self.assertEqual(evaluate_replicates(control, self.rule, [Decimal("10")]).result_classification, "insufficient_data")

    def test_batch_failure_is_scoped_and_does_not_delete_data(self):
        batch = self.control("batch_control", batch_reference="batch-1")
        fail = evaluate_crm(self.control("standard", observed_value_numeric=Decimal("2"), observed_unit=self.ppm, reference_value_numeric=Decimal("1"), reference_unit=self.ppm, reference_source="CRM-SYN"), self.rule)
        result = evaluate_batch(batch, self.rule, [fail], batch_id="batch-1")
        self.assertEqual(result.result_classification, "warning")
        self.assertEqual(result.impact_scope, "batch")
        self.assertIn("batch failure does not", result.scientific_limitations[0].lower())

    def test_rule_set_registry_is_immutable(self):
        registry = RuleSetRegistry()
        registry.register_qaqc(self.rule)
        with self.assertRaises(ValueError):
            registry.register_qaqc(self.rule)

    def context(self, method_id="m1", method_name="ICP-MS", digestion="four-acid"):
        return MethodContext(method_context_id=method_id, version=1, analytical_method=ControlledTerm(id=method_name, label=method_name, vocabulary_version="1.0.0"), digestion_method=ControlledTerm(id=digestion, label=digestion, vocabulary_version="1.0.0"), provenance={"synthetic": True})

    def performance(self, method_id, matrix="rock"):
        return AnalyteMethodPerformance(performance_id=f"perf-{method_id}", analyte=self.au, method_context_id=method_id, unit=self.ppm, matrix=ControlledTerm(id=matrix, label=matrix, vocabulary_version="1.0.0"))

    def test_comparability_defaults_to_insufficient_without_rule(self):
        result = assess_method_comparability(project_id="p1", assessment_id="cmp-1", analyte=self.au, left_context=self.context(), right_context=self.context(method_id="m2"), left_performance=self.performance("m1"), right_performance=self.performance("m2"), left_unit=self.ppm, right_unit=self.ppm, rule_set=ComparabilityRuleSet(rule_set_id="cmp", version="1.0.0", source="synthetic", rationale="test"))
        self.assertEqual(result.decision, "not_assessed")

    def test_explicit_method_pair_can_be_conditionally_comparable(self):
        rules = ComparabilityRuleSet(rule_set_id="cmp", version="1.0.0", source="synthetic", rationale="test", required_factors=["analytical_method", "analyte", "unit"], explicitly_compatible_method_pairs=[("ICP-MS", "ICP-OES")])
        result = assess_method_comparability(project_id="p1", assessment_id="cmp-1", analyte=self.au, left_context=self.context(method_name="ICP-MS"), right_context=self.context(method_id="m2", method_name="ICP-OES"), left_performance=self.performance("m1"), right_performance=self.performance("m2"), left_unit=self.ppm, right_unit=self.ppm, rule_set=rules)
        self.assertIn(result.decision, {"comparable", "conditionally_comparable"})

    def test_explicit_incompatible_pair_is_not_comparable(self):
        rules = ComparabilityRuleSet(rule_set_id="cmp", version="1.0.0", source="synthetic", rationale="test", explicitly_incompatible_method_pairs=[("XRD", "ICP-MS")])
        result = assess_method_comparability(project_id="p1", assessment_id="cmp-1", analyte=self.au, left_context=self.context(method_name="XRD"), right_context=self.context(method_id="m2", method_name="ICP-MS"), left_performance=self.performance("m1"), right_performance=self.performance("m2"), left_unit=self.ppm, right_unit=self.ppm, rule_set=rules)
        self.assertEqual(result.decision, "not_comparable")

    def test_unit_normalization_requires_matching_rule(self):
        rule = UnitConversionRule(conversion_id="ppm-ppb", version="1.0.0", from_unit="ppm", to_unit="ppb", quantity_kind="mass_concentration", factor=Decimal("1000"), source="synthetic-unit-registry", rationale="explicit mass concentration conversion")
        result = normalize_unit(Decimal("1.2"), from_unit="ppm", to_unit="ppb", quantity_kind="mass_concentration", rule=rule)
        self.assertEqual(result["value_standardized"], Decimal("1200.0"))
        with self.assertRaises(ValueError):
            normalize_unit(Decimal("1.2"), from_unit="ppm", to_unit="ppb", quantity_kind="length", rule=rule)

    def test_readiness_ready_with_limitations(self):
        result = assess_scientific_readiness(ScientificReadinessInput(project_id="p1", observation_set_id="set1", algorithm_id="descriptive-statistics", has_canonical_assays=True, mapping_materialization_valid=True, has_method_context=True, method_performance_status="not_assessed", qaqc_results=[], qualified_or_censored_count=1, unit_consistency="consistent", sample_information_status="sufficient", method_comparability="conditionally_comparable"))
        self.assertEqual(result.status, "ready_with_limitations")

    def test_readiness_blocks_scoped_qaqc_fail_when_policy_requires(self):
        fail = evaluate_crm(self.control("standard", observed_value_numeric=Decimal("2"), observed_unit=self.ppm, reference_value_numeric=Decimal("1"), reference_unit=self.ppm, reference_source="CRM-SYN"), self.rule)
        result = assess_scientific_readiness(ScientificReadinessInput(project_id="p1", observation_set_id="set1", algorithm_id="geochemical-interpretation", has_canonical_assays=True, mapping_materialization_valid=True, has_method_context=True, method_performance_status="available", qaqc_results=[fail], qualified_or_censored_count=0, unit_consistency="consistent", sample_information_status="sufficient", method_comparability="comparable"))
        self.assertEqual(result.status, "blocked")

    def test_statistics_integration_retains_failure_with_warning_or_excludes(self):
        fail = evaluate_crm(self.control("standard", observed_value_numeric=Decimal("2"), observed_unit=self.ppm, reference_value_numeric=Decimal("1"), reference_unit=self.ppm, reference_source="CRM-SYN"), self.rule)
        records = [{"sample_id": "s1", "analyte": "Au", "unit": "ppm", "value_numeric": 1, "value_raw": "1", "result_status": "reported", "comparability_decision": "comparable"}]
        retained = prepare_statistics_input(records, qaqc_evaluations=[fail], qaqc_failure_policy="retain_with_warning")
        excluded = prepare_statistics_input(records, qaqc_evaluations=[fail], qaqc_failure_policy="exclude")
        self.assertEqual(len(retained["records"]), 1)
        self.assertEqual(len(excluded["records"]), 0)


if __name__ == "__main__":
    unittest.main()
