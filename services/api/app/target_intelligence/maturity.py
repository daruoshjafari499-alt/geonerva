"""Target maturity (Sprint 4 Part 2 draft): a deterministic, explainable,
MULTIDIMENSIONAL projection computed on demand -- not a stored value and
NEVER a single score or rank.

Every dimension reports: a `state` from a small neutral vocabulary, the
`drivers` (link/evidence ids) behind it, the `missing_information`, the
rule id@version that produced it, and a `note`. The rule set is PROVISIONAL
(domain groupings are scientific policy: ADR-0021 D3/D5) and says so.

Absence is never a finding: "no links", "not_defined" and "none_recorded"
mean "nothing recorded", not "absent in reality" and not "negative".
Scientific maturity is kept entirely separate from any economic notion
(there is none here: no cost, revenue, probability, score or rank).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.evidence.types import EvidenceRecord
from app.scientific_profile.knowledge import classify_knowledge_state
from app.target_intelligence.types import (
    EVIDENCE_DOMAINS,
    EvidenceInfo,
    LinkRecord,
    TargetVersionRecord,
)

RULE_SET_VERSION = "0.1-draft"

# PROVISIONAL domain groupings. Domains not listed in either group are
# reported under `other_domains_linked`, never silently assigned.
GEOLOGICAL_SUPPORT_DOMAINS = ("geological_mapping", "lithology_stratigraphy", "structural_geology")
MINERALIZATION_DOMAINS = ("geochemistry", "drilling", "known_occurrence")

_NONE_RECORDED_NOTE = "'none recorded' means nothing has been recorded, not that none exists."


@dataclass(frozen=True)
class DimensionResult:
    name: str
    state: str
    rule_id: str
    drivers: tuple[str, ...] = ()
    missing_information: tuple[str, ...] = ()
    details: dict = field(default_factory=dict)
    note: str = _NONE_RECORDED_NOTE


@dataclass(frozen=True)
class MaturityProfile:
    rule_set_version: str
    provisional: bool
    lifecycle_state: str | None   # a human process decision, shown separately from the dimensions
    dimensions: dict[str, DimensionResult]


def _classify(info: EvidenceInfo) -> str | None:
    # Reuses the Part 1 projection so "no assessment" -> not_assessed, never known.
    head = EvidenceRecord(id=info.evidence_id, project_id="", evidence_type="n/a", strength=info.strength, status=info.status, version=1)
    return classify_knowledge_state(head=head, has_conflict=info.has_conflict, latest_uncertainty_state=info.latest_uncertainty_state)


def _count(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items()))


def assess_maturity(
    version: TargetVersionRecord | None,
    current_links: list[LinkRecord],
    evidence_info: dict[str, EvidenceInfo],
    lifecycle_state: str | None,
) -> MaturityProfile:
    dims: dict[str, DimensionResult] = {}

    # 1. spatial definition
    geometry = "defined" if (version and version.spatial_object_id) else "not_defined"
    uncertainty = (
        "established"
        if (version and version.positional_uncertainty_m is not None and version.positional_uncertainty_basis)
        else "not_established"
    )
    missing = []
    if geometry == "not_defined":
        missing.append("geometry not defined")
    if uncertainty == "not_established":
        missing.append("positional uncertainty not established")
    dims["spatial_definition"] = DimensionResult(
        name="spatial_definition",
        state=geometry if geometry == "not_defined" else f"defined_uncertainty_{uncertainty}",
        rule_id=f"MAT-SPATIAL@{RULE_SET_VERSION}",
        missing_information=tuple(missing),
        details={"geometry": geometry, "positional_uncertainty": uncertainty},
        note="'not_defined' / 'not_established' mean not recorded yet -- never zero or exact.",
    )

    linked_ids = sorted({l.evidence_id for l in current_links})
    infos = [evidence_info[e] for e in linked_ids if e in evidence_info]
    unknown_info = [e for e in linked_ids if e not in evidence_info]

    # 2. data completeness (coverage only: no reference checklist exists yet)
    covered = sorted({l.evidence_domain for l in current_links})
    dims["data_completeness"] = DimensionResult(
        name="data_completeness",
        state="linked" if current_links else "none_linked",
        rule_id=f"MAT-COVERAGE@{RULE_SET_VERSION}",
        drivers=tuple(sorted(l.id for l in current_links)),
        missing_information=("no deposit-model reference checklist exists, so completeness cannot be assessed",),
        details={
            "domains_covered": covered,
            "domains_with_no_links": [d for d in EVIDENCE_DOMAINS if d not in covered],
            "completeness_vs_reference": "not_assessed",
        },
    )

    # 3. source quality & validation
    no_validation = [i.evidence_id for i in infos if i.validation_status is None]
    dims["source_quality"] = DimensionResult(
        name="source_quality",
        state="linked" if linked_ids else "none_linked",
        rule_id=f"MAT-SOURCE@{RULE_SET_VERSION}",
        drivers=tuple(linked_ids),
        missing_information=tuple(
            (["validation status not recorded for %d evidence row(s)" % len(no_validation)] if no_validation else [])
            + (["no evidence information supplied for %d linked row(s)" % len(unknown_info)] if unknown_info else [])
        ),
        details={
            "strength_counts": _count(i.strength for i in infos),
            "validation_counts": _count((i.validation_status or "not_recorded") for i in infos),
        },
    )

    # 4 & 5. geological support / mineralization evidence (supporting stance only)
    def supporting(name: str, domains: tuple[str, ...], rule: str) -> DimensionResult:
        links = [l for l in current_links if l.stance == "supports" and l.evidence_domain in domains]
        return DimensionResult(
            name=name,
            state="supporting_links_recorded" if links else "no_supporting_links_recorded",
            rule_id=f"{rule}@{RULE_SET_VERSION}",
            drivers=tuple(sorted(l.id for l in links)),
            missing_information=(() if links else ("no supporting evidence linked in: " + ", ".join(domains),)),
            details={
                "domains": list(domains),
                "strength_counts": _count(evidence_info[l.evidence_id].strength for l in links if l.evidence_id in evidence_info),
            },
        )

    dims["geological_support"] = supporting("geological_support", GEOLOGICAL_SUPPORT_DOMAINS, "MAT-GEOSUP")
    dims["mineralization_evidence"] = supporting("mineralization_evidence", MINERALIZATION_DOMAINS, "MAT-MINERAL")
    other = sorted({l.evidence_domain for l in current_links if l.evidence_domain not in GEOLOGICAL_SUPPORT_DOMAINS + MINERALIZATION_DOMAINS})
    dims["mineralization_evidence"].details["other_domains_linked"] = other

    # 6. unresolved uncertainty (via the Part 1 knowledge projection)
    states = {i.evidence_id: _classify(i) for i in infos}
    state_counts = _count(s for s in states.values() if s is not None)
    unresolved = {k: v for k, v in state_counts.items() if k != "known"}
    dims["unresolved_uncertainty"] = DimensionResult(
        name="unresolved_uncertainty",
        state="none_linked" if not infos else ("present" if unresolved else "none_recorded"),
        rule_id=f"MAT-UNCERT@{RULE_SET_VERSION}",
        drivers=tuple(sorted(e for e, s in states.items() if s not in (None, "known"))),
        details={"knowledge_state_counts": state_counts},
        note="Evidence with no uncertainty assessment counts as 'not_assessed', never as 'known'.",
    )

    # 7. contradictory evidence (never dropped)
    contradicting = [l for l in current_links if l.stance == "contradicts"]
    conflicting = [e for e, s in states.items() if s == "conflicting"]
    dims["contradictory_evidence"] = DimensionResult(
        name="contradictory_evidence",
        state="present" if (contradicting or conflicting) else "none_recorded",
        rule_id=f"MAT-CONTRA@{RULE_SET_VERSION}",
        drivers=tuple(sorted([l.id for l in contradicting] + conflicting)),
        details={"contradicting_links": len(contradicting), "conflicting_evidence": len(conflicting)},
    )

    return MaturityProfile(rule_set_version=RULE_SET_VERSION, provisional=True, lifecycle_state=lifecycle_state, dimensions=dims)
