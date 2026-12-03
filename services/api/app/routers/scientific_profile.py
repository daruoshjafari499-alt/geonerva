"""
Sprint 4 / Part 1 -- Project Scientific Profile & Scientific Context API.
Same RLS-passthrough pattern as every other router (ADR-0010). Knowledge
items are computed here from existing evidence/uncertainty/conflict data --
no new storage, per the approved design (ADR-0020).
"""
from fastapi import APIRouter, Depends, HTTPException
from supabase import Client

from app.core.supabase_client import get_request_client
from app.evidence.types import EvidenceRecord
from app.evidence.versioning import compute_current_evidence
from app.scientific_profile.inventory import describe_inventory
from app.scientific_profile.knowledge import build_knowledge_item, find_lineage_root
from app.scientific_profile.types import INVENTORY_CATEGORIES

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["scientific-profile"])


@router.get("/scientific-profile")
def get_scientific_profile(project_id: str, client: Client = Depends(get_request_client)):
    res = client.table("project_scientific_profiles").select("*").eq("project_id", project_id).execute()
    rows = res.data or []
    if not rows:
        return {"profile": None}
    from app.scientific_profile.types import ProfileRecord
    records = [ProfileRecord(id=r["id"], project_id=r["project_id"], version=r["version"], status=r["status"], supersedes_profile_id=r.get("supersedes_profile_id")) for r in rows]
    from app.scientific_profile.versioning import compute_current_profile
    current = compute_current_profile(records)
    if current is None:
        return {"profile": None}
    row = next(r for r in rows if r["id"] == current.id)
    return {"profile": row}


@router.get("/data-inventory")
def get_data_inventory(project_id: str, client: Client = Depends(get_request_client)):
    res = client.table("project_data_inventory").select("*").eq("project_id", project_id).single().execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Project not found or not accessible")
    counts = {k: res.data[k] for k in INVENTORY_CATEGORIES}
    described = describe_inventory(counts)
    return {k: vars(v) for k, v in described.items()}


@router.get("/knowledge")
def get_knowledge(project_id: str, client: Client = Depends(get_request_client)):
    ev_res = client.table("evidence").select("*").eq("project_id", project_id).execute()
    all_evidence = ev_res.data or []
    records = {r["id"]: EvidenceRecord(id=r["id"], project_id=r["project_id"], evidence_type=r["evidence_type"], strength=r["strength"], status=r["status"], version=r["version"], supersedes_evidence_id=r.get("supersedes_evidence_id")) for r in all_evidence}

    by_lineage_root: dict[str, list[EvidenceRecord]] = {}
    for r in records.values():
        # find_lineage_root is guarded against dangling references and
        # cycles (Final Repair review fix) -- see its docstring.
        root = find_lineage_root(records, r)
        by_lineage_root.setdefault(root, []).append(r)

    conflicts_res = client.table("evidence_conflicts").select("evidence_id_a, evidence_id_b").eq("project_id", project_id).execute()
    conflicted_ids = set()
    for c in (conflicts_res.data or []):
        conflicted_ids.add(c["evidence_id_a"])
        conflicted_ids.add(c["evidence_id_b"])

    items = []
    statements = {r["id"]: r["statement"] for r in all_evidence}
    for lineage in by_lineage_root.values():
        head = compute_current_evidence(lineage)
        if head is None:
            continue
        unc_res = (
            client.table("uncertainty_assessments")
            .select("state, created_at")
            .eq("evidence_id", head.id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        latest_state = unc_res.data[0]["state"] if unc_res.data else None
        item = build_knowledge_item(head=head, has_conflict=head.id in conflicted_ids, latest_uncertainty_state=latest_state)
        if item is not None:
            items.append({**vars(item), "statement": statements.get(head.id, "")})
    return {"items": items}


@router.get("/knowledge/{evidence_id}")
def get_knowledge_item(project_id: str, evidence_id: str, client: Client = Depends(get_request_client)):
    all_items = get_knowledge(project_id, client)
    match = next((i for i in all_items["items"] if i["evidence_id"] == evidence_id), None)
    if match is None:
        raise HTTPException(status_code=404, detail="Knowledge item not found or not accessible")
    return match
