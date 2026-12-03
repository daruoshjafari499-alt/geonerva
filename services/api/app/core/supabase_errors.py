"""Safe translation of Supabase/PostgREST database errors to HTTP errors."""
from __future__ import annotations

from fastapi import HTTPException
from postgrest.exceptions import APIError


# SQLSTATE codes that can be produced by the database constraints/triggers used
# by GeoNerva. Messages intentionally do not include raw database text.
_STATUS_BY_CODE = {
    "23505": 409,  # unique_violation: competing immutable successor/head
    "23503": 409,  # foreign_key_violation: referenced row is missing
    "23514": 400,  # check_violation: invalid domain value
    "22P02": 400,  # invalid_text_representation / malformed cast
    "42501": 403,  # insufficient_privilege / RLS or database privilege
    "P0001": 409,  # application trigger invariant
    "42P01": 503,  # undefined_table: migration not installed
    "42883": 503,  # undefined_function: migration/RPC not installed
}

_DETAIL_BY_CODE = {
    "23505": "The requested immutable change conflicts with a newer or competing record.",
    "23503": "A referenced record was not found or is not available in this project.",
    "23514": "The request violates a domain validation rule.",
    "22P02": "One or more request values have an invalid format.",
    "42501": "You are not permitted to perform this operation.",
    "P0001": "The requested change conflicts with the existing immutable history.",
    "42P01": "This capability is not available because the required database migration is not installed.",
    "42883": "This capability is not available because the required database function is not installed.",
}


def supabase_http_exception(error: APIError, *, operation: str) -> HTTPException:
    """Return a safe, stable HTTP error for a Supabase/PostgREST failure.

    The operation label is deliberately not interpolated into the response:
    it is reserved for server-side logging by a future observability layer and
    must not become a way to expose table names, SQL, or database hints.
    """
    del operation
    code = getattr(error, "code", None)
    status_code = _STATUS_BY_CODE.get(code, 502)
    detail = _DETAIL_BY_CODE.get(code, "The database service could not complete the request.")
    return HTTPException(status_code=status_code, detail=detail)


def execute_or_http(query, *, operation: str):
    """Execute a Supabase query and translate only known API errors."""
    try:
        return query.execute()
    except APIError as error:
        raise supabase_http_exception(error, operation=operation) from error
