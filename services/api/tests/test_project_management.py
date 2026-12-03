import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import HTTPException

from app.main import app
from app.routers.projects import (
    CreateProjectRequest,
    UpdateProjectRequest,
    create_project,
    get_project,
    list_projects,
    update_project,
)


class Query:
    def __init__(self, data=None):
        self.data = data or []
        self.calls = []

    def select(self, *fields):
        self.calls.append(("select", fields))
        return self

    def order(self, *args, **kwargs):
        self.calls.append(("order", args, kwargs))
        return self

    def range(self, start, end):
        self.calls.append(("range", start, end))
        return self

    def eq(self, key, value):
        self.calls.append(("eq", key, value))
        return self

    def limit(self, value):
        self.calls.append(("limit", value))
        return self

    def execute(self):
        return SimpleNamespace(data=self.data)


class FakeClient:
    def __init__(self):
        self.tables = {"projects": Query([{"id": "p-1", "name": "Synthetic Copper"}])}
        self.rpc_calls = []

    def table(self, name):
        return self.tables.setdefault(name, Query())

    def rpc(self, name, params):
        self.rpc_calls.append((name, params))
        return Query([{"id": "p-1", "name": params.get("p_name", "Synthetic Copper")}])


class ProjectManagementTests(unittest.TestCase):
    def test_list_is_bounded_and_returns_visible_rows(self):
        client = FakeClient()
        response = list_projects(limit=20, offset=40, client=client)
        self.assertEqual(response["projects"][0]["id"], "p-1")
        self.assertIn(("range", 40, 59), client.tables["projects"].calls)

    def test_get_project_is_project_lookup(self):
        client = FakeClient()
        response = get_project("p-1", client=client)
        self.assertEqual(response["project"]["id"], "p-1")
        self.assertIn(("eq", "id", "p-1"), client.tables["projects"].calls)

    def test_create_uses_auth_aware_rpc_and_never_accepts_user_id(self):
        client = FakeClient()
        body = CreateProjectRequest(
            organization_id="org-1",
            name="Synthetic Copper",
            description="Synthetic project only",
            stage="prospect",
        )
        response = create_project(body, client=client)
        self.assertEqual(response["project"]["id"], "p-1")
        self.assertEqual(client.rpc_calls[0][0], "create_project")
        self.assertNotIn("user_id", client.rpc_calls[0][1])
        self.assertNotIn("created_by", client.rpc_calls[0][1])

    def test_update_uses_auth_aware_rpc(self):
        client = FakeClient()
        response = update_project("p-1", UpdateProjectRequest(name="Renamed"), client=client)
        self.assertEqual(response["project"]["name"], "Renamed")
        self.assertEqual(client.rpc_calls[0][0], "update_project")
        self.assertEqual(client.rpc_calls[0][1]["p_project_id"], "p-1")

    def test_empty_update_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            update_project("p-1", UpdateProjectRequest(), client=FakeClient())
        self.assertEqual(error.exception.status_code, 422)

    def test_router_is_registered(self):
        paths = {route.path for route in app.routes}
        self.assertIn("/api/v1/projects", paths)
        self.assertIn("/api/v1/projects/{project_id}", paths)


if __name__ == "__main__":
    unittest.main()
