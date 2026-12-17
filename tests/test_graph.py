from agent_ops.graph_client import to_principals


def test_agent_identities_are_recognised_and_shared_app_ids_dropped():
    rows = to_principals([
        {"id": "1", "appId": "a", "displayName": "App"},
        {"id": "2", "appId": "b", "displayName": "Agent 1", "@odata.type": "#microsoft.graph.agentIdentity"},
        {"id": "3", "appId": "b", "displayName": "Agent 2", "@odata.type": "#microsoft.graph.agentIdentity"}])
    assert [(r["app_id"], r["is_agent_identity"]) for r in rows] == [("a", False), (None, True), (None, True)]


def test_unknown_guids_are_looked_up_as_people():
    from agent_ops.graph_client import fetch_people

    class Client:
        def request(self, method, url, scope, json):
            assert json["ids"] == ["u1", "x"] and json["types"] == ["user"]
            return type("R", (), {"json": lambda self: {"value": [{"id": "u1", "userPrincipalName": "A@b.c"}]}})()

    assert fetch_people(Client(), ["u1", "x"]) == [
        {"object_id": "u1", "app_id": None, "display_name": "a@b.c", "is_agent_identity": False, "is_user": True}]
