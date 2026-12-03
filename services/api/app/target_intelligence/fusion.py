"""Evidence fusion (Sprint 4 Part 2 draft): an EXPLAINABLE ORGANIZATION of
the evidence linked to a target -- never a score, never a verdict.

Hard rules (tested):
- Every current link is returned; contradicting evidence is never dropped.
- Evidence with no link to the target is UNASSESSED. It is NOT neutral, NOT
  supporting and NOT negative (NOT ASSESSED != KNOWN).
- A domain with no links is reported as "no links recorded" -- never as
  evidence against the target.
- "Insufficient" is a per-domain outcome of a PROVISIONAL rule
  (RULE_INSUFFICIENT_DOMAIN), pending geologist approval (ADR-0021 D5).
"""
from __future__ import annotations

from dataclasses import dataclass

from app.target_intelligence.types import EVIDENCE_DOMAINS, EvidenceInfo, LinkRecord

RULE_INSUFFICIENT_DOMAIN = "FUS-INSUFFICIENT-DOMAIN@0.1-draft"
_LOW_STRENGTH = {"weak", "unknown"}


@dataclass(frozen=True)
class DomainFusion:
    domain: str
    supports: tuple[str, ...]      # link ids
    contradicts: tuple[str, ...]
    neutral: tuple[str, ...]
    insufficient: bool             # provisional rule, see RULE_INSUFFICIENT_DOMAIN
    insufficient_reason: str | None


@dataclass(frozen=True)
class FusionResult:
    by_stance: dict[str, tuple[LinkRecord, ...]]
    by_domain: dict[str, DomainFusion]
    unassessed_evidence_ids: tuple[str, ...]
    domains_with_no_links: tuple[str, ...]
    note: str


def fuse(
    current_links: list[LinkRecord],
    evidence_info: dict[str, EvidenceInfo],
    project_evidence_ids: list[str],
) -> FusionResult:
    by_stance: dict[str, list[LinkRecord]] = {"supports": [], "contradicts": [], "neutral": []}
    per_domain: dict[str, list[LinkRecord]] = {}
    for link in current_links:
        by_stance[link.stance].append(link)
        per_domain.setdefault(link.evidence_domain, []).append(link)

    by_domain: dict[str, DomainFusion] = {}
    for domain in EVIDENCE_DOMAINS:
        links = per_domain.get(domain, [])
        if not links:
            continue
        strengths = [evidence_info[l.evidence_id].strength if l.evidence_id in evidence_info else "unknown" for l in links]
        insufficient = all(s in _LOW_STRENGTH for s in strengths)
        by_domain[domain] = DomainFusion(
            domain=domain,
            supports=tuple(l.id for l in links if l.stance == "supports"),
            contradicts=tuple(l.id for l in links if l.stance == "contradicts"),
            neutral=tuple(l.id for l in links if l.stance == "neutral"),
            insufficient=insufficient,
            insufficient_reason=(
                "All linked evidence in this domain has strength weak or unknown (provisional rule)."
                if insufficient else None
            ),
        )

    linked_evidence = {l.evidence_id for l in current_links}
    unassessed = tuple(sorted(e for e in set(project_evidence_ids) if e not in linked_evidence))
    return FusionResult(
        by_stance={k: tuple(v) for k, v in by_stance.items()},
        by_domain=by_domain,
        unassessed_evidence_ids=unassessed,
        domains_with_no_links=tuple(d for d in EVIDENCE_DOMAINS if d not in per_domain),
        note="Unassessed evidence and domains with no links are NOT negative findings; they mean nothing has been recorded yet.",
    )
