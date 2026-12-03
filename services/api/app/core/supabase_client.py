"""
Per-request Supabase client, scoped to the caller's own JWT.

Deliberate design choice for Sprint 2 Part 1 (see ADR-0010): FastAPI does not
re-implement its own JWT verification or authorization logic. It extracts the
bearer token from the incoming request and hands it to a Supabase client
configured with the anon key; every subsequent query goes through PostgREST
*as that user*, so Postgres RLS -- not FastAPI -- is the actual security
boundary. An invalid, expired, or missing token simply results in Supabase
rejecting the request (401/403), which we surface as-is.

This avoids "Do NOT create a second authorization system" from the Sprint 2
directive: there is only one authorization system (RLS), and this is the
minimum real integration with it.
"""
from fastapi import Header, HTTPException
from supabase import create_client, Client

from app.core.config import settings


def get_request_client(authorization: str | None = Header(default=None)) -> Client:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")

    token = authorization.split(" ", 1)[1]

    if not settings.supabase_url or not settings.supabase_anon_key:
        # Fails loudly rather than silently falling back to an unscoped client.
        raise HTTPException(
            status_code=500,
            detail="Supabase URL/anon key not configured on the API service",
        )

    client = create_client(settings.supabase_url, settings.supabase_anon_key)
    # postgrest-py: attach the user's JWT so RLS evaluates as that user,
    # not as the anon role.
    client.postgrest.auth(token)
    client.storage._client.headers["Authorization"] = f"Bearer {token}"
    return client
