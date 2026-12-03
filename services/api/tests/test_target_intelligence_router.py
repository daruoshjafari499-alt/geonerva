import unittest
from unittest.mock import Mock

from fastapi import HTTPException
from postgrest.exceptions import APIError
from pydantic import ValidationError

from app.routers.target_intelligence import (
    CreateTargetRequest,
    CreateVersionRequest,
    EvidenceLinkRequest,
    LifecycleRequest,
    _link,
    append_lifecycle_event,
    append_evidence_link,
    create_target,
    create_target_version,
    list_evidence_links,
    list_lifecycle_events,
    list_target_versions,
)
from app.core.supabase_errors import supabase_http_exception


class Query:
    def __init__(self, data=None):
        self.data = data or []
        self.calls = []

    def select(self, *args, **kwargs):
        self.calls.append(("select", args, kwargs))
        return self

    def eq(self, key, value):
        self.calls.append(("eq", key, value))
        return self

    def order(self, *args, **kwargs):
        self.calls.append(("order", args, kwargs))
        return self

    def limit(self, *args, **kwargs):
        self.calls.append(("limit", args, kwargs))
        return self

    def insert(self, row):
        self.calls.append(("insert", row))
        self.inserted = row
        return self

    def execute(self):
        if hasattr(self, "inserted"):
            return Mock(data=[self.inserted])
        return Mock(data=self.data)


class FakeClient:
    def __init__(self, tables=None, rpc_result=None, rpc_results=None):
        self.tables = tables or {}
        self.rpc_result = rpc_result
        self.rpc_results = rpc_results or {}
        self.rpc_calls = []

    def table(self, name):
        return self.tables.setdefault(name, Query())

    def rpc(self, name, params):
        self.rpc_calls.append((name, params))
        result = self.rpc_results.get(name, self.rpc_result)
        return Query([result] if result is not None else [])


class ErrorQuery(Query):
    def __init__(self, error):
        super().__init__()
        self.error = error

    def execute(self):
        raise self.error


class TargetRouterTests(unittest.TestCase):
    def test_link_mapper_accepts_current_links_view_shape(self):
        link = _link({
            "link_id": "l1", "target_id": "t1", "evidence_id": "e1", "project_id": "p1",
            "evidence_domain": "geochemistry", "stance": "supports",
            "stance_reason": "Assay corroborates the interpretation.", "version": 1,
            "supersedes_link_id": None, "created_at": "2026-01-01T00:00:00Z",
        })

        self.assertEqual(link.id, "l1")
        self.assertEqual(link.target_id, "t1")

    def test_create_target_uses_atomic_rpc_and_returns_state(self):
        state = {"target_id": "t1", "name": "Vein zone", "lifecycle_state": "candidate"}
        client = FakeClient(rpc_result="t1", tables={"target_current_state": Query([state])})
        request = CreateTargetRequest(target_level="target", name="Vein zone")

        result = create_target("p1", request, client)

        self.assertEqual(result, state)
        self.assertEqual(client.rpc_calls[0][0], "create_exploration_target")
        self.assertEqual(client.rpc_calls[0][1]["p_project_id"], "p1")
        self.assertEqual(client.rpc_calls[0][1]["p_name"], "Vein zone")

    def test_version_creation_uses_atomic_rpc(self):
        client = FakeClient(rpc_result={"id": "v2", "version": 2, "supersedes_version_id": "v1"})
        result = create_target_version("p1", "t1", CreateVersionRequest(name="Refined", reason="new mapping"), client)

        self.assertEqual(result["version"], 2)
        self.assertEqual(client.rpc_calls[0][0], "append_exploration_target_version")
        self.assertEqual(client.rpc_calls[0][1]["p_target_id"], "t1")

    def test_evidence_creation_uses_atomic_rpc(self):
        client = FakeClient(rpc_result={"id": "l2", "version": 2, "supersedes_link_id": "l1"})
        request = EvidenceLinkRequest(evidence_id="e1", evidence_domain="other", stance="contradicts", stance_reason="new review")
        result = append_evidence_link("p1", "t1", request, client)

        self.assertEqual(result["supersedes_link_id"], "l1")
        self.assertEqual(client.rpc_calls[0][0], "append_target_evidence_link")

    def test_history_endpoints_return_explicit_collections(self):
        client = FakeClient(tables={
            "exploration_target_versions": Query([{"id": "v1", "version": 1}]),
            "target_lifecycle_events": Query([{"id": "e1", "seq": 1}]),
            "target_evidence_links": Query([{"id": "l1", "version": 1}]),
        })

        self.assertIn("versions", list_target_versions("p1", "t1", client))
        self.assertIn("events", list_lifecycle_events("p1", "t1", client))
        self.assertIn("links", list_evidence_links("p1", "t1", client))

    def test_create_target_rejects_zero_uncertainty_before_database(self):
        client = FakeClient(rpc_result="never-called")

        with self.assertRaises(ValidationError):
            CreateTargetRequest(target_level="target", name="Bad", positional_uncertainty_m=0)

        self.assertFalse(client.rpc_calls)

    def test_lifecycle_rejects_invalid_transition_before_insert(self):
        latest = Query([{"seq": 1, "to_state": "candidate"}])
        client = FakeClient(tables={"target_lifecycle_events": latest})
        request = LifecycleRequest(to_state="prioritized", reason="skip review")

        with self.assertRaises(HTTPException) as ctx:
            append_lifecycle_event("p1", "t1", request, client)

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertFalse(any(call[0] == "insert" for call in latest.calls))

    def test_first_lifecycle_event_is_candidate(self):
        events = Query([])
        client = FakeClient(
            tables={"target_lifecycle_events": events},
            rpc_results={"append_target_lifecycle_event": {"seq": 1, "to_state": "candidate"}},
        )
        request = LifecycleRequest(to_state="candidate", reason="created by geologist")

        result = append_lifecycle_event("p1", "t1", request, client)

        self.assertEqual(result["to_state"], "candidate")
        self.assertEqual(client.rpc_calls[-1][0], "append_target_lifecycle_event")
        self.assertEqual(client.rpc_calls[-1][1]["p_to_state"], "candidate")

    def test_request_models_reject_invalid_domain_values_and_blank_text(self):
        with self.assertRaises(ValidationError):
            CreateTargetRequest(target_level="prospect", name="Valid")
        with self.assertRaises(ValidationError):
            CreateTargetRequest(target_level="target", name="   ")
        with self.assertRaises(ValidationError):
            LifecycleRequest(to_state="candidate", reason="   ")
        with self.assertRaises(ValidationError):
            EvidenceLinkRequest(evidence_id="e1", evidence_domain="other", stance="supports", stance_reason="   ")
        with self.assertRaises(ValidationError):
            EvidenceLinkRequest(evidence_id="e1", evidence_domain="other", stance="maybe", stance_reason="reason")

    def test_request_models_require_uncertainty_basis(self):
        with self.assertRaises(ValidationError):
            CreateTargetRequest(target_level="target", name="Target", positional_uncertainty_m=10)
        with self.assertRaises(ValidationError):
            CreateVersionRequest(name="Revision", positional_uncertainty_m=10)

    def test_database_conflict_is_translated_without_raw_details(self):
        error = APIError({"code": "23505", "message": "secret table and constraint details"})
        translated = supabase_http_exception(error, operation="test")
        self.assertEqual(translated.status_code, 409)
        self.assertNotIn("secret", translated.detail)
        self.assertIn("conflicts", translated.detail)

    def test_lifecycle_database_error_becomes_http_conflict(self):
        error = APIError({"code": "23505", "message": "duplicate key value"})
        latest = ErrorQuery(error)
        client = FakeClient(tables={"target_lifecycle_events": latest})
        request = LifecycleRequest(to_state="candidate", reason="created")

        with self.assertRaises(HTTPException) as ctx:
            append_lifecycle_event("p1", "t1", request, client)

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertNotIn("duplicate", ctx.exception.detail)


if __name__ == "__main__":
    unittest.main()
