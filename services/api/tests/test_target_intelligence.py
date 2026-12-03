"""
Tests for Sprint 4 / Part 2 DRAFT -- Target Intelligence (domain logic only).
No database is involved; the SQL in 0014 is NOT exercised here (see
tests/db/012_target_intelligence.sql, which has not been run).

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import dataclasses
import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from app.common.versioning import CrossProjectSupersessionError, SelfSupersessionError, VersionMismatchError
from app.target_intelligence.fusion import fuse
from app.target_intelligence.lifecycle import (
    ALLOWED_TRANSITIONS,
    LifecycleError,
    current_state,
    validate_event_chain,
    validate_transition,
)
from app.target_intelligence.maturity import MaturityProfile, assess_maturity
from app.target_intelligence.types import (
    EVIDENCE_DOMAINS,
    LIFECYCLE_STATES,
    EvidenceInfo,
    LifecycleEvent,
    LinkRecord,
    TargetVersionRecord,
)
from app.target_intelligence.versioning import current_links, current_version

T0 = datetime(2026, 1, 1, 12, 0, 0)
MIGRATION = Path(__file__).resolve().parents[3] / "infra" / "supabase" / "migrations" / "0014_target_intelligence_foundation.sql"


def ver(id_, version=1, supersedes=None, minutes=0, spatial=None, unc=None, basis=None, target="t1", project="p1"):
    return TargetVersionRecord(
        id=id_, target_id=target, project_id=project, version=version, created_at=T0 + timedelta(minutes=minutes),
        supersedes_version_id=supersedes, name=f"v{version}", spatial_object_id=spatial,
        positional_uncertainty_m=unc, positional_uncertainty_basis=basis,
    )


def link(id_, evidence, domain="geochemistry", stance="supports", version=1, supersedes=None, minutes=0, target="t1"):
    return LinkRecord(
        id=id_, target_id=target, evidence_id=evidence, project_id="p1", evidence_domain=domain, stance=stance,
        stance_reason="because", version=version, created_at=T0 + timedelta(minutes=minutes), supersedes_link_id=supersedes,
    )


def info(evidence, strength="moderate", status="active", conflict=False, unc=None, validation=None):
    return EvidenceInfo(evidence_id=evidence, strength=strength, status=status, has_conflict=conflict,
                        latest_uncertainty_state=unc, validation_status=validation)


def event(seq, frm, to, reason="r", minutes=0):
    return LifecycleEvent(target_id="t1", seq=seq, from_state=frm, to_state=to, reason=reason, created_at=T0 + timedelta(minutes=minutes))


class LifecycleTests(unittest.TestCase):
    def test_first_event_must_be_candidate_with_null_from(self):
        validate_transition(None, "candidate", "created")
        with self.assertRaises(LifecycleError):
            validate_transition(None, "prioritized", "created")

    def test_reason_is_required(self):
        with self.assertRaises(LifecycleError):
            validate_transition("candidate", "under_review", "   ")

    def test_allowed_and_forbidden_transitions(self):
        validate_transition("candidate", "under_review", "r")
        validate_transition("rejected", "under_review", "new evidence")
        with self.assertRaises(LifecycleError):
            validate_transition("candidate", "prioritized", "skips review")
        with self.assertRaises(LifecycleError):
            validate_transition("withdrawn", "under_review", "terminal")

    def test_unknown_state_rejected(self):
        with self.assertRaises(LifecycleError):
            validate_transition("candidate", "confirmed_deposit", "r")

    def test_no_state_means_confirmed_deposit(self):
        self.assertFalse(any(("confirm" in s or "deposit" in s or "resource" in s or "reserve" in s) for s in LIFECYCLE_STATES))

    def test_valid_chain_and_current_state(self):
        chain = [event(1, None, "candidate"), event(2, "candidate", "under_review", minutes=1), event(3, "under_review", "prioritized", minutes=2)]
        validate_event_chain(chain)
        self.assertEqual(current_state(chain), "prioritized")

    def test_gap_in_seq_rejected(self):
        with self.assertRaises(LifecycleError):
            validate_event_chain([event(1, None, "candidate"), event(3, "candidate", "under_review")])

    def test_from_state_must_match_previous(self):
        with self.assertRaises(LifecycleError):
            validate_event_chain([event(1, None, "candidate"), event(2, "under_review", "prioritized")])

    def test_no_events_means_no_state_not_candidate(self):
        self.assertIsNone(current_state([]))

    def test_current_state_as_of_reproduces_the_past(self):
        chain = [event(1, None, "candidate", minutes=0), event(2, "candidate", "under_review", minutes=10)]
        self.assertEqual(current_state(chain, as_of=T0 + timedelta(minutes=5)), "candidate")
        self.assertIsNone(current_state(chain, as_of=T0 - timedelta(minutes=1)))

    def test_python_transition_table_matches_the_migration(self):
        sql = MIGRATION.read_text()
        body = sql[sql.index("allowed := case prev_to"):sql.index("if not allowed then")]
        parsed = {}
        for frm, targets in re.findall(r"when '(\w+)'\s+then new\.to_state in \(([^)]*)\)", body):
            parsed[frm] = frozenset(re.findall(r"'(\w+)'", targets))
        parsed["withdrawn"] = frozenset()  # the SQL `else false` branch
        self.assertEqual(parsed, dict(ALLOWED_TRANSITIONS))

    def test_vocabularies_match_the_migration_checks(self):
        sql = MIGRATION.read_text()
        for state in LIFECYCLE_STATES:
            self.assertIn(f"'{state}'", sql)
        for domain in EVIDENCE_DOMAINS:
            self.assertIn(f"'{domain}'", sql)


class VersioningTests(unittest.TestCase):
    def test_current_version_is_the_chain_head(self):
        versions = [ver("a", 1), ver("b", 2, supersedes="a", minutes=5)]
        self.assertEqual(current_version(versions).id, "b")

    def test_as_of_reproduces_a_past_version(self):
        versions = [ver("a", 1), ver("b", 2, supersedes="a", minutes=5)]
        self.assertEqual(current_version(versions, as_of=T0 + timedelta(minutes=1)).id, "a")
        self.assertIsNone(current_version(versions, as_of=T0 - timedelta(minutes=1)))

    def test_reuses_shared_versioning_rules(self):
        from app.common.versioning import VersionedRecord, validate_new_version
        prev = VersionedRecord(id="a", project_id="p1", version=1, supersedes_id=None)
        validate_new_version(previous=prev, new_id="b", new_project_id="p1", new_version=2)
        with self.assertRaises(VersionMismatchError):
            validate_new_version(previous=prev, new_id="b", new_project_id="p1", new_version=9)
        with self.assertRaises(SelfSupersessionError):
            validate_new_version(previous=prev, new_id="a", new_project_id="p1", new_version=2)
        with self.assertRaises(CrossProjectSupersessionError):
            validate_new_version(previous=prev, new_id="b", new_project_id="p2", new_version=2)

    def test_current_links_one_head_per_evidence_pair(self):
        links = [link("l1", "e1", stance="supports"), link("l2", "e1", stance="contradicts", version=2, supersedes="l1", minutes=5), link("l3", "e2")]
        heads = {l.id for l in current_links(links)}
        self.assertEqual(heads, {"l2", "l3"})

    def test_current_links_as_of_uses_the_stance_valid_at_that_time(self):
        links = [link("l1", "e1", stance="supports"), link("l2", "e1", stance="contradicts", version=2, supersedes="l1", minutes=5)]
        past = current_links(links, as_of=T0 + timedelta(minutes=1))
        self.assertEqual([(l.id, l.stance) for l in past], [("l1", "supports")])

    def test_superseded_links_are_not_deleted_from_the_input(self):
        links = [link("l1", "e1"), link("l2", "e1", version=2, supersedes="l1", minutes=5)]
        current_links(links)
        self.assertEqual(len(links), 2)


class FusionTests(unittest.TestCase):
    def test_contradicting_evidence_is_never_dropped(self):
        links = [link("l1", "e1", stance="supports"), link("l2", "e2", stance="contradicts")]
        result = fuse(links, {"e1": info("e1"), "e2": info("e2")}, ["e1", "e2"])
        self.assertEqual([l.id for l in result.by_stance["contradicts"]], ["l2"])
        self.assertEqual([l.id for l in result.by_stance["supports"]], ["l1"])

    def test_unlinked_evidence_is_unassessed_not_neutral(self):
        result = fuse([link("l1", "e1")], {"e1": info("e1")}, ["e1", "e2", "e3"])
        self.assertEqual(result.unassessed_evidence_ids, ("e2", "e3"))
        self.assertEqual(result.by_stance["neutral"], ())

    def test_domains_with_no_links_are_listed_not_scored(self):
        result = fuse([link("l1", "e1", domain="geochemistry")], {"e1": info("e1")}, ["e1"])
        self.assertIn("structural_geology", result.domains_with_no_links)
        self.assertNotIn("geochemistry", result.domains_with_no_links)
        self.assertNotIn("structural_geology", result.by_domain)

    def test_insufficient_is_a_per_domain_provisional_outcome(self):
        links = [link("l1", "e1", domain="geochemistry"), link("l2", "e2", domain="drilling")]
        result = fuse(links, {"e1": info("e1", strength="weak"), "e2": info("e2", strength="strong")}, ["e1", "e2"])
        self.assertTrue(result.by_domain["geochemistry"].insufficient)
        self.assertFalse(result.by_domain["drilling"].insufficient)

    def test_fusion_is_deterministic(self):
        links = [link("l1", "e1"), link("l2", "e2", stance="neutral", domain="geophysics")]
        infos = {"e1": info("e1"), "e2": info("e2")}
        self.assertEqual(fuse(links, infos, ["e1", "e2", "e9"]), fuse(list(reversed(links)), infos, ["e9", "e2", "e1"]))

    def test_result_carries_an_explicit_not_negative_note(self):
        result = fuse([], {}, [])
        self.assertIn("NOT negative", result.note)


class MaturityTests(unittest.TestCase):
    def test_empty_target_reports_nothing_recorded_not_negative(self):
        profile = assess_maturity(ver("a"), [], {}, "candidate")
        d = profile.dimensions
        self.assertEqual(d["spatial_definition"].state, "not_defined")
        self.assertEqual(d["data_completeness"].state, "none_linked")
        self.assertEqual(d["geological_support"].state, "no_supporting_links_recorded")
        self.assertEqual(d["mineralization_evidence"].state, "no_supporting_links_recorded")
        self.assertEqual(d["unresolved_uncertainty"].state, "none_linked")
        self.assertEqual(d["contradictory_evidence"].state, "none_recorded")
        self.assertTrue(all("none recorded" in x.note or "not" in x.note for x in d.values()))

    def test_missing_version_is_handled(self):
        profile = assess_maturity(None, [], {}, None)
        self.assertEqual(profile.dimensions["spatial_definition"].state, "not_defined")
        self.assertIsNone(profile.lifecycle_state)

    def test_positional_uncertainty_requires_value_and_basis(self):
        with_both = assess_maturity(ver("a", spatial="so1", unc=250.0, basis="map scale"), [], {}, None)
        no_basis = assess_maturity(ver("a", spatial="so1", unc=250.0, basis=None), [], {}, None)
        self.assertEqual(with_both.dimensions["spatial_definition"].state, "defined_uncertainty_established")
        self.assertEqual(no_basis.dimensions["spatial_definition"].state, "defined_uncertainty_not_established")

    def test_no_uncertainty_assessment_is_not_assessed_never_known(self):
        links = [link("l1", "e1")]
        profile = assess_maturity(ver("a"), links, {"e1": info("e1", unc=None)}, "candidate")
        u = profile.dimensions["unresolved_uncertainty"]
        self.assertEqual(u.state, "present")
        self.assertEqual(u.details["knowledge_state_counts"], {"not_assessed": 1})

    def test_explicit_known_assessment_is_not_flagged(self):
        profile = assess_maturity(ver("a"), [link("l1", "e1")], {"e1": info("e1", unc="known")}, None)
        self.assertEqual(profile.dimensions["unresolved_uncertainty"].state, "none_recorded")

    def test_contradictions_are_visible_in_their_own_dimension(self):
        links = [link("l1", "e1", stance="contradicts"), link("l2", "e2", stance="supports")]
        profile = assess_maturity(ver("a"), links, {"e1": info("e1", unc="known"), "e2": info("e2", unc="known")}, None)
        c = profile.dimensions["contradictory_evidence"]
        self.assertEqual(c.state, "present")
        self.assertIn("l1", c.drivers)

    def test_conflicting_evidence_counts_as_contradictory(self):
        profile = assess_maturity(ver("a"), [link("l1", "e1")], {"e1": info("e1", conflict=True, unc="known")}, None)
        self.assertEqual(profile.dimensions["contradictory_evidence"].state, "present")

    def test_supporting_evidence_is_grouped_by_provisional_domain_map(self):
        links = [link("l1", "e1", domain="structural_geology"), link("l2", "e2", domain="geochemistry"), link("l3", "e3", domain="geophysics")]
        infos = {k: info(k, unc="known") for k in ("e1", "e2", "e3")}
        d = assess_maturity(ver("a"), links, infos, None).dimensions
        self.assertEqual(d["geological_support"].drivers, ("l1",))
        self.assertEqual(d["mineralization_evidence"].drivers, ("l2",))
        # Only domains in NEITHER group are reported as "other"; structural_geology belongs to the geological group.
        self.assertEqual(d["mineralization_evidence"].details["other_domains_linked"], ["geophysics"])

    def test_neutral_and_contradicting_links_do_not_count_as_support(self):
        links = [link("l1", "e1", domain="geochemistry", stance="neutral"), link("l2", "e2", domain="geochemistry", stance="contradicts")]
        d = assess_maturity(ver("a"), links, {"e1": info("e1"), "e2": info("e2")}, None).dimensions
        self.assertEqual(d["mineralization_evidence"].state, "no_supporting_links_recorded")

    def test_completeness_vs_reference_stays_not_assessed(self):
        d = assess_maturity(ver("a"), [link("l1", "e1")], {"e1": info("e1")}, None).dimensions
        self.assertEqual(d["data_completeness"].details["completeness_vs_reference"], "not_assessed")

    def test_profile_is_provisional_and_versioned_and_rule_ids_present(self):
        profile = assess_maturity(ver("a"), [], {}, None)
        self.assertTrue(profile.provisional)
        self.assertEqual(profile.rule_set_version, "0.1-draft")
        for dim in profile.dimensions.values():
            self.assertTrue(dim.rule_id.endswith("@0.1-draft"))

    def test_lifecycle_state_is_reported_separately_from_dimensions(self):
        profile = assess_maturity(ver("a"), [], {}, "prioritized")
        self.assertEqual(profile.lifecycle_state, "prioritized")
        self.assertNotIn("lifecycle", " ".join(profile.dimensions))

    def test_maturity_is_deterministic(self):
        args = (ver("a"), [link("l1", "e1"), link("l2", "e2", stance="contradicts")], {"e1": info("e1"), "e2": info("e2")}, "candidate")
        self.assertEqual(assess_maturity(*args), assess_maturity(*args))

    def test_no_score_rank_probability_or_economic_fields_exist(self):
        forbidden = ("score", "rank", "priority", "probab", "confidence", "cost", "revenue", "profit", "econom", "budget", "price", "resource", "reserve", "tonnage", "grade_estimate")
        names = {f.name for f in dataclasses.fields(MaturityProfile)}
        names |= {f.name for f in dataclasses.fields(next(iter(assess_maturity(ver("a"), [], {}, None).dimensions.values())).__class__)}
        profile = assess_maturity(ver("a"), [link("l1", "e1")], {"e1": info("e1")}, "candidate")
        for dim in profile.dimensions.values():
            names |= set(dim.details.keys()) | {dim.name, dim.state}
        for name in names:
            for word in forbidden:
                self.assertNotIn(word, name.lower(), f"'{name}' looks like a score/economic concept")

    def test_schema_has_no_score_or_economic_columns(self):
        sql = MIGRATION.read_text().lower()
        code = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))
        for word in ("score", "probab", "cost", "revenue", "profit", "tonnage", "reserve"):
            self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
