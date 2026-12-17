import pytest

from agent_ops import app_deploy, installer


class FakeClient:
    """A workspace that starts with the given items and records what is created, updated and deleted."""

    def __init__(self, items=()):
        self.items, self.calls = list(items), []

    def log(self, message):
        pass

    def list(self, url):
        return list(self.items)

    def operation(self, method, url, body=None):
        self.calls.append((method, url.rsplit("/", 1)[-1]))
        if url.endswith("/items"):
            item = {"id": f"id{len(self.items)}", "type": body["type"], "displayName": body["displayName"]}
            self.items.append(item)
            return item
        return {}

    def request(self, method, url, json=None):
        self.calls.append((method, url.rsplit("/", 1)[-1], *([json["displayName"]] if json else [])))


@pytest.fixture(autouse=True)
def in_temp_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


WS = {"id": "ws", "displayName": "W"}


def test_second_install_updates_instead_of_creating():
    client = FakeClient()
    for _ in range(2):
        inst = installer.Installer(client, WS, installer.load_state())
        inst.locate()
        inst.ensure(installer.PIPELINE, {"a.json": "{}"})
    assert [c for c in client.calls] == [("POST", "items"), ("POST", "updateDefinition")]


def test_an_item_deleted_in_fabric_is_created_again():
    client = FakeClient()
    inst = installer.Installer(client, WS, {"workspace_id": "ws", "items": {installer.PIPELINE: "gone"}})
    inst.locate()
    assert inst.ensure(installer.PIPELINE, {"a.json": "{}"}) == "id0"


def test_uninstall_leaves_other_items_alone():
    client = FakeClient([{"id": "mine", "type": "Lakehouse", "displayName": "AgentOps_LH"},
                         {"id": "theirs", "type": "Lakehouse", "displayName": "Sales_LH"}])
    inst = installer.Installer(client, WS, {})
    inst.locate()
    assert inst.uninstall() == ["AgentOps_LH"]
    assert client.calls == [("DELETE", "mine")]


def test_missing_node_gives_a_reason_not_a_crash(monkeypatch):
    monkeypatch.setattr(app_deploy.shutil, "which", lambda name: None)
    with pytest.raises(app_deploy.AppSkipped, match="Node"):
        app_deploy.deploy({}, "ws", log=lambda m: None)


def test_create_waits_for_a_name_fabric_has_not_released(monkeypatch):
    """Deleting an item keeps its name reserved for some minutes."""
    from agent_ops.fabric_client import FabricError

    waits = []
    monkeypatch.setattr(installer.time, "sleep", waits.append)
    client = FakeClient()
    create, refusals = client.operation, [1, 2]

    def operation(method, url, body=None):
        if refusals:
            refusals.pop()
            raise FabricError(409, "ItemDisplayNameNotAvailableYet", "wait")
        return create(method, url, body)

    client.operation = operation
    inst = installer.Installer(client, WS, {})
    assert inst.ensure(installer.LAKEHOUSE) == "id0"
    assert len(waits) == 2


def test_other_create_errors_are_not_retried():
    from agent_ops.fabric_client import FabricError

    client = FakeClient()

    def operation(method, url, body=None):
        raise FabricError(403, "InsufficientPrivileges", "no")

    client.operation = operation
    with pytest.raises(FabricError, match="403"):
        installer.Installer(client, WS, {}).ensure(installer.LAKEHOUSE)


def test_app_is_renamed_before_it_is_deleted():
    """A deleted app keeps its name for days, which would block the next install."""
    client = FakeClient([{"id": "app", "type": "AppBackend", "displayName": "Agent Ops"}])
    inst = installer.Installer(client, WS, {})
    inst.locate()
    inst.uninstall()
    (rename, _, name), delete = client.calls
    assert rename == "PATCH" and name.startswith("Agent Ops removed ")
    assert delete == ("DELETE", "app")


def test_failed_deploy_reports_what_rayfin_said():
    out = "[rayfin] item: Resolving\n\n❌ Deployment failed: Fabric API error: 409 Conflict\n   Details: Name exists\n   RootActivityId: x"
    assert app_deploy.reason(out) == "Deployment failed: Fabric API error: 409 Conflict. Details: Name exists"
    assert app_deploy.reason("nothing useful") == "Rayfin gave no reason"


def test_rayfin_exits_zero_when_a_connector_fails_but_we_do_not_call_that_deployed(monkeypatch, tmp_path):
    out = ('⚠️  Connector "registry" apply failed: DAB server responded with error: 400 Bad Request\n'
           "   Details: duplicate node\n🎉 Project is now deployed to Fabric!")
    monkeypatch.setattr(app_deploy.shutil, "which", lambda name: name)
    monkeypatch.setattr(app_deploy.resources, "render_app", lambda folder, values: None)
    monkeypatch.setattr(app_deploy, "_run", lambda command, cwd, what: type("R", (), {
        "returncode": 0, "stdout": out if what == "rayfin up" else "", "stderr": ""}))
    with pytest.raises(app_deploy.AppSkipped, match='Connector "registry" apply failed.*duplicate node'):
        app_deploy.deploy({}, "ws", log=lambda m: None)


def test_restored_app_is_pointed_at_the_new_database():
    """It comes back still connected to the database that was deleted with it."""
    import base64
    import json

    old = {"datasources": [{"sourceItemId": "old-db", "sourceType": "SqlDbNative", "objects": ["keep"]}]}
    parts = [{"path": "graphql-definition.json", "payload": base64.b64encode(json.dumps(old).encode()).decode()},
             {"path": ".platform", "payload": "e30="}]
    client, sent = FakeClient([{"id": "gql", "type": "GraphQLApi", "displayName": "Agent_Ops_gql"},
                               {"id": "theirs", "type": "GraphQLApi", "displayName": "Sales_API"}]), []

    def operation(method, url, body=None):
        if url.endswith("getDefinition"):
            return {"definition": {"parts": parts}}
        sent.append((url, body))
        return {}

    client.operation = operation
    inst = installer.Installer(client, WS, {"workspace_id": "ws", "items": {installer.DATABASE: "new-db"}})
    inst._repoint_app_database()
    (url, body), = sent
    assert url.endswith("/items/gql/updateDefinition")
    (part,) = body["definition"]["parts"]
    assert json.loads(base64.b64decode(part["payload"]))["datasources"] == [
        {"sourceItemId": "new-db", "sourceType": "SqlDbNative", "objects": ["keep"]}]


def test_a_removed_app_is_restored_under_its_own_name(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(installer.app_deploy, "deploy", lambda values, ws, log: client.calls.append("deploy"))
    monkeypatch.setattr(installer.Installer, "_repoint_app_database", lambda self: client.calls.append("repoint"))
    monkeypatch.setattr(client, "list", lambda url: [
        {"id": "other", "type": "Notebook", "displayName": "Agent Ops removed 1"},
        {"id": "older", "type": "AppBackend", "displayName": "Agent Ops removed 1"},
        {"id": "app", "type": "AppBackend", "displayName": "Agent Ops removed 2"},
    ] if url.endswith("recoverableItems") else [])
    ids = {n: n for n in (installer.DATABASE, installer.MODEL, installer.PIPELINE)}
    installer.Installer(client, WS, {"workspace_id": "ws", "items": ids}).app()
    assert client.calls == [("POST", "recover"), ("PATCH", "app", "Agent Ops"), "repoint", "deploy"]


@pytest.mark.parametrize("version, fine", [("v24.16.0", True), ("v22.0.0", True), ("v18.20.1", False)])
def test_old_node_is_named_before_anything_is_created(monkeypatch, version, fine):
    monkeypatch.setattr(app_deploy.shutil, "which", lambda name: name)
    monkeypatch.setattr(app_deploy.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": version + "\n"}))
    problem = app_deploy.node_problem()
    assert (problem is None) if fine else (version in problem)


def test_rayfin_account_is_read_from_its_status(monkeypatch):
    def status(code, text):  # Rayfin prints its status on stderr
        monkeypatch.setattr(app_deploy, "_run", lambda *a: type("R", (), {"returncode": code, "stdout": "", "stderr": text}))
        return app_deploy.signed_in_as()
    assert status(0, "Signed in\n   Identity:  user\n   User:      me@example.com\n") == "me@example.com"
    assert status(0, "Signed in") == app_deploy.UNNAMED
    assert status(1, "Not signed in") is None
