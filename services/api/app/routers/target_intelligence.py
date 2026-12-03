"""Target Intelligence API.

The router is deliberately a thin RLS-passthrough layer: authorization is
performed by Supabase/Postgres policies and triggers. Domain validation here
only provides early, readable errors; the database remains authoritative.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from supabase import Client

from app.core.supabase_client import get_request_client
from app.core.supabase_errors import execute_or_http
from app.target_intelligence.fusion import fuse
from app.target_intelligence.lifecycle import LifecycleError, validate_transition
from app.target_intelligence.maturity import assess_maturity
from app.target_intelligence.types import EvidenceInfo, LinkRecord, TargetVersionRecord
from app.target_intelligence.versioning import current_links, current_version

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["target-intelligence"])


class CreateTargetRequest(BaseModel):
    target_level: Literal["zone", "target"]
    origin_type: Literal["human_defined", "imported"] = "human_defined"
    name: str = Field(min_length=1, max_length=200)
    target_type: str | None = None
    geological_context: str | None = None
    commodity_interest: list[str] | None = None
    spatial_object_id: str | None = None
    positional_uncertainty_m: float | None = Field(default=None, gt=0)
    positional_uncertainty_basis: str | None = None
    reason: str | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("target_type", "geological_context", "positional_uncertainty_basis", "reason")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("commodity_interest")
    @classmethod
    def validate_commodity_interest(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        normalized = [item.strip() for item in value]
        if any(not item for item in normalized):
            raise ValueError("commodity_interest items must not be blank")
        return normalized

    @model_validator(mode="after")
    def uncertainty_requires_basis(self):
        if self.positional_uncertainty_m is not None and not self.positional_uncertainty_basis:
            raise ValueError("positional_uncertainty_basis is required when uncertainty is provided")
        return self


class CreateVersionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    target_type: str | None = None
    geological_context: str | None = None
    commodity_interest: list[str] | None = None
    spatial_object_id: str | None = None
    positional_uncertainty_m: float | None = Field(default=None, gt=0)
    positional_uncertainty_basis: str | None = None
    reason: str | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("target_type", "geological_context", "positional_uncertainty_basis", "reason")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("commodity_interest")
    @classmethod
    def validate_commodity_interest(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        normalized = [item.strip() for item in value]
        if any(not item for item in normalized):
            raise ValueError("commodity_interest items must not be blank")
        return normalized

    @model_validator(mode="after")
    def uncertainty_requires_basis(self):
        if self.positional_uncertainty_m is not None and not self.positional_uncertainty_basis:
            raise ValueError("positional_uncertainty_basis is required when uncertainty is provided")
        return self


class LifecycleRequest(BaseModel):
    to_state: Literal["candidate", "under_review", "prioritized", "deferred", "rejected", "withdrawn"]
    reason: str = Field(min_length=1, max_length=2000)

    @field_validator("reason")
    @classmethod
    def reason_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("reason must not be blank")
        return value


class EvidenceLinkRequest(BaseModel):
    evidence_id: str
    evidence_domain: Literal[
        "geological_mapping", "lithology_stratigraphy", "structural_geology", "geochemistry",
        "geophysics", "drilling", "field_observation", "remote_sensing", "known_occurrence",
        "external_analysis", "other",
    ]
    stance: Literal["supports", "contradicts", "neutral"]
    stance_reason: str = Field(min_length=1, max_length=2000)

    @field_validator("evidence_id")
    @classmethod
    def evidence_id_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("evidence_id must not be blank")
        return value

    @field_validator("stance_reason")
    @classmethod
    def stance_reason_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("stance_reason must not be blank")
        return value


def _one(client: Client, table: str, **filters: str) -> dict[str, Any]:
    query = client.table(table).select("*")
    for key, value in filters.items():
        query = query.eq(key, value)
    result = execute_or_http(query.limit(1), operation="read target")
    if not result.data:
        raise HTTPException(status_code=404, detail="Target not found or not accessible")
    return result.data[0]


def _target_version(row: dict[str, Any]) -> TargetVersionRecord:
    created = row.get("created_at")
    if isinstance(created, str):
        created = datetime.fromisoformat(created.replace("Z", "+00:00"))
    return TargetVersionRecord(
        id=row["id"], target_id=row["target_id"], project_id=row["project_id"],
        version=row["version"], created_at=created,
        supersedes_version_id=row.get("supersedes_version_id"), name=row.get("name", ""),
        spatial_object_id=row.get("spatial_object_id"),
        positional_uncertainty_m=row.get("positional_uncertainty_m"),
        positional_uncertainty_basis=row.get("positional_uncertainty_basis"),
    )


def _link(row: dict[str, Any]) -> LinkRecord:
    created = row.get("created_at")
    if isinstance(created, str):
        created = datetime.fromisoformat(created.replace("Z", "+00:00"))
    return LinkRecord(
        # The current-links SQL view exposes the primary key as `link_id`,
        # while the base table exposes it as `id`. Accept both shapes so the
        # projection remains compatible with either source.
        id=row.get("id") or row["link_id"], target_id=row["target_id"], evidence_id=row["evidence_id"],
        project_id=row["project_id"], evidence_domain=row["evidence_domain"],
        stance=row["stance"], stance_reason=row["stance_reason"], version=row["version"],
        created_at=created, supersedes_link_id=row.get("supersedes_link_id"),
    )


def _current_target_rows(client: Client, project_id: str, target_id: str | None = None) -> list[dict[str, Any]]:
    query = client.table("target_current_state").select("*").eq("project_id", project_id)
    if target_id:
        query = query.eq("target_id", target_id)
    return execute_or_http(query, operation="read target state").data or []


def _rpc_row(result: Any, *, operation: str) -> dict[str, Any]:
    data = result.data
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    raise HTTPException(status_code=502, detail=f"{operation} returned no record")


@router.get("/targets")
def list_targets(project_id: str, client: Client = Depends(get_request_client)):
    return {"targets": _current_target_rows(client, project_id)}


@router.post("/targets", status_code=201)
def create_target(project_id: str, body: CreateTargetRequest, client: Client = Depends(get_request_client)):
    params = {
        "p_project_id": project_id, "p_target_level": body.target_level,
        "p_origin_type": body.origin_type, "p_name": body.name,
        "p_target_type": body.target_type, "p_geological_context": body.geological_context,
        "p_commodity_interest": body.commodity_interest, "p_spatial_object_id": body.spatial_object_id,
        "p_positional_uncertainty_m": body.positional_uncertainty_m,
        "p_positional_uncertainty_basis": body.positional_uncertainty_basis,
        "p_reason": body.reason,
    }
    result = execute_or_http(client.rpc("create_exploration_target", params), operation="create target")
    target_id = result.data
    if isinstance(target_id, list):
        target_id = target_id[0] if target_id else None
    if isinstance(target_id, dict):
        target_id = target_id.get("id") or target_id.get("create_exploration_target")
    if not target_id:
        raise HTTPException(status_code=502, detail="Target creation RPC returned no target id")
    rows = _current_target_rows(client, project_id, str(target_id))
    return rows[0] if rows else {"target_id": target_id}


@router.get("/targets/{target_id}")
def get_target(project_id: str, target_id: str, client: Client = Depends(get_request_client)):
    rows = _current_target_rows(client, project_id, target_id)
    if not rows:
        raise HTTPException(status_code=404, detail="Target not found or not accessible")
    return rows[0]


@router.get("/targets/{target_id}/versions")
def list_target_versions(project_id: str, target_id: str, client: Client = Depends(get_request_client)):
    result = execute_or_http(
        client.table("exploration_target_versions")
        .select("*")
        .eq("project_id", project_id)
        .eq("target_id", target_id)
        .order("version", desc=False),
        operation="read target version history",
    )
    return {"versions": result.data or []}


@router.post("/targets/{target_id}/versions", status_code=201)
def create_target_version(project_id: str, target_id: str, body: CreateVersionRequest, client: Client = Depends(get_request_client)):
    result = execute_or_http(client.rpc("append_exploration_target_version", {
        "p_project_id": project_id, "p_target_id": target_id, **{
            f"p_{key}": value for key, value in body.model_dump().items()
        },
    }), operation="create target version")
    return _rpc_row(result, operation="create target version")


@router.post("/targets/{target_id}/lifecycle", status_code=201)
def append_lifecycle_event(project_id: str, target_id: str, body: LifecycleRequest, client: Client = Depends(get_request_client)):
    events = execute_or_http(
        client.table("target_lifecycle_events").select("seq,to_state").eq("project_id", project_id).eq("target_id", target_id).order("seq", desc=True).limit(1),
        operation="read lifecycle state",
    ).data or []
    if events:
        from_state = events[0]["to_state"]
        seq = events[0]["seq"] + 1
    else:
        from_state = None
        seq = 1
    try:
        validate_transition(from_state, body.to_state, body.reason)
    except LifecycleError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result = execute_or_http(client.rpc("append_target_lifecycle_event", {
        "p_project_id": project_id, "p_target_id": target_id,
        "p_to_state": body.to_state, "p_reason": body.reason,
    }), operation="create lifecycle event")
    return _rpc_row(result, operation="create lifecycle event")


@router.get("/targets/{target_id}/lifecycle")
def list_lifecycle_events(project_id: str, target_id: str, client: Client = Depends(get_request_client)):
    result = execute_or_http(
        client.table("target_lifecycle_events")
        .select("*")
        .eq("project_id", project_id)
        .eq("target_id", target_id)
        .order("seq", desc=False),
        operation="read lifecycle history",
    )
    return {"events": result.data or []}


@router.post("/targets/{target_id}/evidence-links", status_code=201)
def append_evidence_link(project_id: str, target_id: str, body: EvidenceLinkRequest, client: Client = Depends(get_request_client)):
    result = execute_or_http(client.rpc("append_target_evidence_link", {
        "p_project_id": project_id, "p_target_id": target_id,
        "p_evidence_id": body.evidence_id, "p_evidence_domain": body.evidence_domain,
        "p_stance": body.stance, "p_stance_reason": body.stance_reason,
    }), operation="create evidence link")
    return _rpc_row(result, operation="create evidence link")


@router.get("/targets/{target_id}/evidence-links")
def list_evidence_links(project_id: str, target_id: str, client: Client = Depends(get_request_client)):
    result = execute_or_http(
        client.table("target_evidence_links")
        .select("*")
        .eq("project_id", project_id)
        .eq("target_id", target_id)
        .order("evidence_id", desc=False)
        .order("version", desc=False),
        operation="read evidence link history",
    )
    return {"links": result.data or []}


@router.get("/targets/{target_id}/intelligence")
def get_target_intelligence(project_id: str, target_id: str, client: Client = Depends(get_request_client)):
    target_rows = _current_target_rows(client, project_id, target_id)
    if not target_rows:
        raise HTTPException(status_code=404, detail="Target not found or not accessible")
    target = target_rows[0]
    versions_res = execute_or_http(
        client.table("exploration_target_versions").select("*").eq("project_id", project_id).eq("target_id", target_id),
        operation="read target intelligence versions",
    )
    versions = [_target_version(row) for row in (versions_res.data or [])]
    links_res = execute_or_http(
        client.table("target_evidence_current_links").select("*").eq("project_id", project_id).eq("target_id", target_id),
        operation="read target evidence links",
    )
    links = [_link(row) for row in (links_res.data or [])]
    evidence_rows = execute_or_http(
        client.table("evidence").select("*").eq("project_id", project_id),
        operation="read target evidence",
    ).data or []
    evidence_info: dict[str, EvidenceInfo] = {}
    evidence_ids = []
    for evidence in evidence_rows:
        evidence_id = evidence["id"]
        evidence_ids.append(evidence_id)
        conflicts = execute_or_http(
            client.table("evidence_conflicts").select("id").eq("project_id", project_id).or_(f"evidence_id_a.eq.{evidence_id},evidence_id_b.eq.{evidence_id}").limit(1),
            operation="read evidence conflicts",
        ).data or []
        uncertainty = execute_or_http(
            client.table("uncertainty_assessments").select("state").eq("project_id", project_id).eq("evidence_id", evidence_id).order("created_at", desc=True).limit(1),
            operation="read evidence uncertainty",
        ).data or []
        evidence_info[evidence_id] = EvidenceInfo(
            evidence_id=evidence_id, strength=evidence.get("strength", "unknown"),
            status=evidence.get("status", "active"), has_conflict=bool(conflicts),
            latest_uncertainty_state=uncertainty[0]["state"] if uncertainty else None,
        )
    fusion = fuse(links, evidence_info, evidence_ids)
    maturity = assess_maturity(current_version(versions), links, evidence_info, target.get("lifecycle_state"))
    return {
        "target": target,
        "fusion": {
            "by_stance": {key: [vars(item) for item in value] for key, value in fusion.by_stance.items()},
            "by_domain": {key: vars(value) for key, value in fusion.by_domain.items()},
            "unassessed_evidence_ids": list(fusion.unassessed_evidence_ids),
            "domains_with_no_links": list(fusion.domains_with_no_links),
            "note": fusion.note,
        },
        "maturity": {
            "rule_set_version": maturity.rule_set_version, "provisional": maturity.provisional,
            "lifecycle_state": maturity.lifecycle_state,
            "dimensions": {key: vars(value) for key, value in maturity.dimensions.items()},
        },
    }
