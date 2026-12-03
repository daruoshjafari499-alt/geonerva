"""
Sprint 2 / Part 1 -- Data Ingestion Foundation.

UPLOAD -> REGISTER -> STORE -> BASIC IDENTIFICATION only. No parsing,
validation of file *contents*, or scientific classification here -- that is
the Data Validation phase (Sprint 2 / Part 2).

Every write goes through the caller's own Supabase session (see
app.core.supabase_client.get_request_client), so RLS -- not this file --
decides who is allowed to do what. This router only adds the parts RLS can't:
hashing, basic MIME/extension classification, and the storage path
convention.
"""
import hashlib
import mimetypes
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from supabase import Client

from app.core.config import settings
from app.core.supabase_client import get_request_client

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["ingestion"])

DOCUMENT_EXTENSIONS = {".pdf": "report", ".docx": "report", ".doc": "report", ".txt": "field_note"}
IMAGE_EXTENSIONS = {".jpg": "image", ".jpeg": "image", ".png": "image", ".tif": "image", ".tiff": "image"}
DATASET_EXTENSIONS = {".csv": "csv", ".xlsx": "xlsx", ".xls": "xls"}


class UploadResult(BaseModel):
    kind: Literal["document", "dataset"]
    id: str
    storage_path: str
    sha256_hash: str
    duplicate_of: str | None = None


def _classify(filename: str) -> tuple[Literal["document", "dataset"], str]:
    """Basic identification only -- extension-based, no content parsing.
    Returns (target_table_kind, type_value). Unknown extensions land in
    documents/other rather than being silently dropped."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext in DATASET_EXTENSIONS:
        return "dataset", DATASET_EXTENSIONS[ext]
    if ext in IMAGE_EXTENSIONS:
        return "document", IMAGE_EXTENSIONS[ext]
    if ext in DOCUMENT_EXTENSIONS:
        return "document", DOCUMENT_EXTENSIONS[ext]
    return "document", "other"


async def _read_and_hash(file: UploadFile) -> tuple[bytes, str]:
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(status_code=413, detail="File exceeds max upload size")
    digest = hashlib.sha256(content).hexdigest()
    return content, digest


def _safe_storage_filename(filename: str | None) -> str:
    """Keep the user-visible name in metadata, but never trust it as a path."""
    raw = (filename or "unknown").replace("\\", "/")
    name = raw.rsplit("/", 1)[-1].strip()
    return name or "unknown"


@router.get("/documents")
def list_documents(project_id: str, client: Client = Depends(get_request_client)):
    # RLS on `documents` decides what comes back -- no project_id membership
    # check duplicated here.
    res = client.table("documents").select("*").eq("project_id", project_id).execute()
    return res.data


@router.get("/datasets")
def list_datasets(project_id: str, client: Client = Depends(get_request_client)):
    res = client.table("datasets").select("*").eq("project_id", project_id).execute()
    return res.data


@router.post("/documents", response_model=UploadResult)
async def upload_document(
    project_id: str,
    file: UploadFile = File(...),
    client: Client = Depends(get_request_client),
):
    return await _upload(project_id, file, client, kind_hint="document")


@router.post("/datasets", response_model=UploadResult)
async def upload_dataset(
    project_id: str,
    file: UploadFile = File(...),
    client: Client = Depends(get_request_client),
):
    return await _upload(project_id, file, client, kind_hint="dataset")


async def _upload(project_id: str, file: UploadFile, client: Client, kind_hint: str) -> UploadResult:
    content, sha256_hash = await _read_and_hash(file)
    original_filename = file.filename or "unknown"
    safe_filename = _safe_storage_filename(original_filename)
    kind, type_value = _classify(original_filename)
    mime_type = file.content_type or mimetypes.guess_type(original_filename)[0] or "application/octet-stream"

    # We need the organization_id for the storage path convention; fetch it
    # through the same RLS-scoped client (fails with a normal 401/403/empty
    # result if the caller isn't actually a member of this project).
    project_res = client.table("projects").select("organization_id").eq("id", project_id).single().execute()
    if not project_res.data:
        raise HTTPException(status_code=404, detail="Project not found or not accessible")
    organization_id = project_res.data["organization_id"]

    folder = "documents" if kind == "document" else "datasets"
    storage_path = f"organizations/{organization_id}/projects/{project_id}/{folder}/{safe_filename}"

    # Duplicate check (informational only -- "do not build complicated
    # deduplication workflows yet"): if this exact hash already exists for
    # this project, log it and return the existing record's id instead of a
    # new one, but do not block the upload with an error.
    table = "documents" if kind == "document" else "datasets"
    existing = (
        client.table(table)
        .select("id, storage_path")
        .eq("project_id", project_id)
        .eq("sha256_hash", sha256_hash)
        .execute()
    )
    if existing.data:
        client.table("ingestion_events").insert({
            "project_id": project_id,
            ("document_id" if kind == "document" else "dataset_id"): existing.data[0]["id"],
            "event_type": "duplicate_detected",
            "status": "success",
            "message": f"Re-uploaded file matches existing {kind} by sha256 hash",
        }).execute()
        return UploadResult(
            kind=kind, id=existing.data[0]["id"], storage_path=existing.data[0]["storage_path"],
            sha256_hash=sha256_hash, duplicate_of=existing.data[0]["id"],
        )

    # Store the original artifact first, unmodified -- immutable source
    # artifact principle (Sprint 2 directive §7).
    try:
        client.storage.from_("project-files").upload(
            storage_path, content, {"content-type": mime_type}
        )
    except Exception as exc:  # Supabase storage client raises on any HTTP error
        raise HTTPException(status_code=502, detail=f"Storage upload failed: {exc}") from exc

    row = {
        "project_id": project_id,
        "storage_path": storage_path,
        "format": original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else "unknown",
        "file_name": original_filename,
        "mime_type": mime_type,
        "file_size": len(content),
        "sha256_hash": sha256_hash,
    }
    if kind == "document":
        row["title"] = original_filename
        row["document_type"] = type_value
    else:
        row["name"] = original_filename
        row["dataset_type"] = type_value

    inserted = client.table(table).insert(row).execute()
    if not inserted.data:
        raise HTTPException(status_code=500, detail="Storage upload succeeded but metadata registration failed")
    new_id = inserted.data[0]["id"]

    client.table("ingestion_events").insert({
        "project_id": project_id,
        ("document_id" if kind == "document" else "dataset_id"): new_id,
        "event_type": "upload_completed",
        "status": "success",
        "message": f"{kind} registered",
    }).execute()

    return UploadResult(kind=kind, id=new_id, storage_path=storage_path, sha256_hash=sha256_hash)
