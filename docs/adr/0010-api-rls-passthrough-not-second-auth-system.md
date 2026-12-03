# ADR-0010: FastAPI passes the caller's JWT through to Supabase; RLS is the only authorization system

**Decision**: `app/core/supabase_client.py` builds a Supabase client per request, authenticated with the caller's own bearer token (anon key + `postgrest.auth(token)`). Every ingestion endpoint queries/writes through this client. FastAPI holds no independent role/permission logic for project data — it does not re-check "is this user an editor of this project" itself.

**Context**: The Sprint 2 directive explicitly says: reuse existing helper functions, do NOT create a second authorization system, and if JWT auth is only documented but not implemented, either implement the minimum real verification or don't expose an insecure endpoint. Sprint 1 had documented FastAPI JWT validation that didn't actually exist yet.

**Alternatives**: FastAPI independently verifying the JWT (signature/JWKS) and then querying with the service role key, re-implementing its own membership/role checks — rejected: this is exactly the "second authorization system" the directive warns against, and it's an easy way for the two systems (FastAPI's checks vs. the DB's RLS) to drift out of sync over time. Passthrough means there is structurally only one place authorization logic lives.

**Consequences**: A request with a missing/malformed `Authorization` header is rejected by FastAPI itself (fast 401, no DB round-trip). Everything else — is this user a member of this project, can they upload, can they see this file — is decided by Postgres RLS on the exact same policies the pgTAP suite already validates. FastAPI's role shrinks to what only it can usefully do: hashing, basic file-type identification, and the storage-path convention.
