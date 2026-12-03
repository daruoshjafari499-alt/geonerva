"""
Sprint 3 / Part 2 -- Project Memory & Provenance API. Minimal, per directive
section 26 ("if needed, minimal and backward-compatible"). Same
RLS-passthrough client as every other router (ADR-0010) -- no new
authorization system. Pre-validates with app/memory/{versioning,provenance}.py
before hitting the DB, but the DB's own triggers/constraints
(0010_project_memory_and_provenance.sql) remain the actual authority.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from supabase import Client

from app.core.supabase_client import get_request_client
from app.memory.provenance import ProvenanceLinkTargetError, requires_evidence, validate_exactly_one_target
from app.memory.types import ENTRY_TYPES, MemoryEntryRecord
from app.memory.versioning import compute_current_entry, validate_new_version

router = APIRouter(prefix="/api/v1/projects/{project_id}/memory", tags=["memory"])


class ProvenanceLinkRequest(BaseModel):
    target_field: str  # one of app.memory.types.PROVENANCE_TARGET_FIELDS
    target_id: str
    source_row_number: int | None = None
    source_field_name: str | None = None


class CreateMemoryEntryRequest(BaseModel):
    entry_type: str
    title: str
    content: dict = {}
    reason: str | None = None
    supersedes_entry_id: str | None = None
    links: list[ProvenanceLinkRequest] = []


@router.post("")
def create_memory_entry(project_id: str, body: CreateMemoryEntryRequest, client: Client = Depends(get_request_client)):
    if body.entry_type not in ENTRY_TYPES:
        raise HTTPException(status_code=400, detail=f"entry_type must be one of {sorted(ENTRY_TYPES)}")
    if requires_evidence(body.entry_type) and not body.links:
        raise HTTPException(status_code=400, detail="a derived_fact entry requires at least one provenance link")

    version = 1
    if body.supersedes_entry_id:
        prev = client.table("project_memory_entries").select("*").eq("id", body.supersedes_entry_id).eq("project_id", project_id).single().execute()
        if not prev.data:
            raise HTTPException(status_code=404, detail="supersedes_entry_id not found or not accessible")
        version = prev.data["version"] + 1
        prev_record = MemoryEntryRecord(
            id=prev.data["id"], project_id=prev.data["project_id"], entry_type=prev.data["entry_type"],
            version=prev.data["version"], status=prev.data["status"], supersedes_entry_id=prev.data.get("supersedes_entry_id"),
        )
        try:
            # Pre-validate client-side (self-supersede, cross-project,
            # version sequence) before hitting the DB -- the DB's own
            # constraints (project_memory_no_self_supersede,
            # app.validate_memory_entry_supersedes trigger) remain the real
            # authority; this just gives a clearer error earlier.
            # new_id="" is a safe placeholder: the new row's id is
            # DB-generated after insert, so a client-supplied
            # supersedes_entry_id can never actually equal it -- self-
            # supersession is structurally impossible through this API path
            # and is really only reachable (and tested) via a direct insert.
            validate_new_version(previous=prev_record, new_id="", new_project_id=project_id, new_version=version)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    entry_row = {
        "project_id": project_id, "entry_type": body.entry_type, "title": body.title,
        "content": body.content, "reason": body.reason,
        "supersedes_entry_id": body.supersedes_entry_id, "version": version,
    }
    inserted = client.table("project_memory_entries").insert(entry_row).execute()
    if not inserted.data:
        raise HTTPException(status_code=403, detail="Not permitted to create a memory entry (viewer role, or invalid supersession)")
    entry_id = inserted.data[0]["id"]

    for link in body.links:
        try:
            validate_exactly_one_target({link.target_field: link.target_id})
        except ProvenanceLinkTargetError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        link_row = {
            "project_memory_entry_id": entry_id, "project_id": project_id,
            link.target_field: link.target_id,
            "source_row_number": link.source_row_number, "source_field_name": link.source_field_name,
        }
        client.table("memory_provenance_links").insert(link_row).execute()

    return inserted.data[0]


@router.get("")
def list_memory_entries(project_id: str, client: Client = Depends(get_request_client)):
    res = client.table("project_memory_entries").select("*").eq("project_id", project_id).execute()
    return res.data


@router.get("/{entry_id}")
def get_memory_entry(project_id: str, entry_id: str, client: Client = Depends(get_request_client)):
    res = client.table("project_memory_entries").select("*").eq("id", entry_id).eq("project_id", project_id).single().execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Memory entry not found or not accessible")
    return res.data


@router.get("/{entry_id}/lineage")
def get_memory_entry_lineage(project_id: str, entry_id: str, client: Client = Depends(get_request_client)):
    """Walks the supersedes_entry_id chain (both directions) to return the
    full version lineage plus the computed current entry, and returns the
    provenance links for the requested entry."""
    all_entries_res = client.table("project_memory_entries").select("*").eq("project_id", project_id).execute()
    all_entries = all_entries_res.data or []
    by_id = {e["id"]: e for e in all_entries}
    if entry_id not in by_id:
        raise HTTPException(status_code=404, detail="Memory entry not found or not accessible")

    # Walk backward (supersedes_entry_id) and forward (who supersedes this)
    # to collect every entry in this one fact's lineage.
    lineage_ids = {entry_id}
    frontier = [entry_id]
    while frontier:
        current = frontier.pop()
        prev_id = by_id[current].get("supersedes_entry_id")
        if prev_id and prev_id not in lineage_ids:
            lineage_ids.add(prev_id)
            frontier.append(prev_id)
        for other in all_entries:
            if other.get("supersedes_entry_id") == current and other["id"] not in lineage_ids:
                lineage_ids.add(other["id"])
                frontier.append(other["id"])

    lineage = [by_id[i] for i in lineage_ids]
    records = [
        MemoryEntryRecord(
            id=e["id"], project_id=e["project_id"], entry_type=e["entry_type"],
            version=e["version"], status=e["status"], supersedes_entry_id=e.get("supersedes_entry_id"),
        )
        for e in lineage
    ]
    current = compute_current_entry(records)

    links_res = client.table("memory_provenance_links").select("*").eq("project_memory_entry_id", entry_id).execute()

    return {
        "lineage": lineage,
        "current_entry_id": current.id if current else None,
        "provenance_links": links_res.data,
    }
