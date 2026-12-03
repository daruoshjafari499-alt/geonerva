"""Project Management API; project ownership remains a database/RLS concern."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from supabase import Client

from app.core.supabase_client import get_request_client
from app.core.supabase_errors import execute_or_http

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])

ProjectStage = Literal[
    "prospect",
    "reconnaissance",
    "geological_evidence",
    "exploration_target",
    "drill_target",
    "mineralized_body_model",
    "resource_definition",
    "mining_study",
    "development_decision",
]


class CreateProjectRequest(BaseModel):
    organization_id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    stage: ProjectStage = "prospect"
    jurisdiction_id: str | None = None


class UpdateProjectRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    stage: ProjectStage | None = None
    jurisdiction_id: str | None = None


def _first_row(data):
    if isinstance(data, list):
        return data[0] if data else None
    return data


@router.get("")
def list_projects(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    client: Client = Depends(get_request_client),
):
    """Return projects visible to the caller through Supabase RLS."""
    result = execute_or_http(
        client.table("projects")
        .select("id,organization_id,jurisdiction_id,name,description,stage,created_at,updated_at,created_by")
        .order("created_at", desc=True)
        .range(offset, offset + limit - 1),
        operation="list projects",
    )
    return {"projects": result.data or [], "limit": limit, "offset": offset}


@router.get("/{project_id}")
def get_project(project_id: str, client: Client = Depends(get_request_client)):
    result = execute_or_http(
        client.table("projects")
        .select("id,organization_id,jurisdiction_id,name,description,stage,created_at,updated_at,created_by")
        .eq("id", project_id)
        .limit(1),
        operation="get project",
    )
    row = _first_row(result.data)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found or not accessible")
    return {"project": row}


@router.post("", status_code=201)
def create_project(body: CreateProjectRequest, client: Client = Depends(get_request_client)):
    """Create through a future auth.uid()-aware RPC; never accept created_by/user_id."""
    result = execute_or_http(
        client.rpc(
            "create_project",
            {
                "p_organization_id": body.organization_id,
                "p_name": body.name,
                "p_description": body.description,
                "p_stage": body.stage,
                "p_jurisdiction_id": body.jurisdiction_id,
            },
        ),
        operation="create project",
    )
    row = _first_row(result.data)
    if row is None:
        raise HTTPException(status_code=502, detail="The project service returned no project")
    return {"project": row}


@router.patch("/{project_id}")
def update_project(project_id: str, body: UpdateProjectRequest, client: Client = Depends(get_request_client)):
    payload = body.model_dump(exclude_unset=True)
    if not payload:
        raise HTTPException(status_code=422, detail="At least one project field is required")
    result = execute_or_http(
        client.rpc(
            "update_project",
            {
                "p_project_id": project_id,
                "p_name": payload.get("name"),
                "p_description": payload.get("description"),
                "p_stage": payload.get("stage"),
                "p_jurisdiction_id": payload.get("jurisdiction_id"),
            },
        ),
        operation="update project",
    )
    row = _first_row(result.data)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found or not accessible")
    return {"project": row}
