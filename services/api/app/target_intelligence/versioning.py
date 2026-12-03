"""Versioning/current-state helpers for target versions and evidence links
(Sprint 4 Part 2 draft). Thin adapters over app/common/versioning.py -- the
same linear-lineage logic as memory, evidence and scientific profiles.

`as_of` reproduces a past state from immutable rows: records created after
`as_of` are ignored and the head is recomputed. (Evidence info must be
supplied by the caller as of the same moment.)"""
from __future__ import annotations

from datetime import datetime

from app.common.versioning import VersionedRecord, compute_head
from app.target_intelligence.types import LinkRecord, TargetVersionRecord


def current_version(versions: list[TargetVersionRecord], as_of: datetime | None = None) -> TargetVersionRecord | None:
    visible = [v for v in versions if as_of is None or v.created_at <= as_of]
    if not visible:
        return None
    by_id = {v.id: v for v in visible}
    head = compute_head([VersionedRecord(id=v.id, project_id=v.project_id, version=v.version, supersedes_id=v.supersedes_version_id) for v in visible])
    return by_id[head.id] if head else None


def current_links(links: list[LinkRecord], as_of: datetime | None = None) -> list[LinkRecord]:
    """One head link per (target, evidence) pair. Superseded links are not
    returned here but are never deleted."""
    visible = [l for l in links if as_of is None or l.created_at <= as_of]
    groups: dict[tuple[str, str], list[LinkRecord]] = {}
    for l in visible:
        groups.setdefault((l.target_id, l.evidence_id), []).append(l)
    heads: list[LinkRecord] = []
    for group in groups.values():
        by_id = {l.id: l for l in group}
        head = compute_head([VersionedRecord(id=l.id, project_id=l.project_id, version=l.version, supersedes_id=l.supersedes_link_id) for l in group])
        if head is not None:
            heads.append(by_id[head.id])
    return sorted(heads, key=lambda l: (l.evidence_domain, l.evidence_id))
