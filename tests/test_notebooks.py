"""Runs both rendered notebooks for real, against local Delta tables and a stand-in for Fabric."""

import json
import sys
import types

import pytest

pytest.importorskip("deltalake")
import pandas as pd
from deltalake import DeltaTable

from agent_ops import resources
from conftest import OBJECT_ID, USER

LH = {"name": "AgentOps_LH", "id": "lh", "workspace_id": "ws"}


class FakeDb:
    """Answers the three SELECTs and records every write."""

    def __init__(self):
        self.tables = {"app_settings": pd.DataFrame([("time_zone", "UTC")], columns=["key", "value"]),
                       "principal_registry": pd.DataFrame(
                           [(OBJECT_ID, "Agent", "Bot", "o@example.com", "Claude Code", False)],
                           columns=["principal_key", "label", "agent_name", "owner_upn", "tool", "mixed"]),
                       "alias_override": pd.DataFrame(columns=["alias_key", "principal_key", "action"])}
        self.writes = []

    def query(self, sql):
        frame = next(frame for name, frame in self.tables.items() if name in sql)
        return None if frame.empty else frame  # Fabric returns None, not an empty frame

    def cursor(self):
        return self

    def execute(self, sql, *params):
        assert sql.count("?") == len(params)
        self.writes.append((" ".join(sql.split()), params))

    def commit(self):
        pass


@pytest.fixture
def fabric(tmp_path, monkeypatch, events, graph):
    db = FakeDb()
    nbu = types.ModuleType("notebookutils")
    nbu.credentials = types.SimpleNamespace(getToken=lambda audience: "token")
    nbu.runtime = types.SimpleNamespace(context={"defaultLakehouseWorkspaceId": "ws", "defaultLakehouseId": "lh"})
    nbu.data = types.SimpleNamespace(connect_to_artifact=lambda *a: db)
    monkeypatch.setitem(sys.modules, "notebookutils", nbu)
    graph_file = tmp_path / "graph.json"
    graph_file.write_text(json.dumps(graph))

    by_day = {}
    for e in events:
        by_day.setdefault(e["CreationTime"][:10], []).append(e)

    def run(name, **params):
        nb = json.loads(resources.render_notebook(name, LH))
        scope = {"__name__": "__main__"}
        saved_path, saved_modules = list(sys.path), {k: v for k, v in sys.modules.items() if k.startswith("agent_ops")}
        for k in saved_modules:
            del sys.modules[k]
        try:
            for cell in (c for c in nb["cells"] if c["cell_type"] == "code"):
                code = "".join(cell["source"])
                code = code.replace('ROOT = f"abfss://', 'ROOT = LOCAL_ROOT or f"abfss://')
                code = code.replace("/lakehouse/default/Files/agent_ops/graph_principals.json", graph_file.as_posix())
                scope["LOCAL_ROOT"] = (tmp_path / "Tables").as_posix()
                exec(compile(code, name, "exec"), scope)
                if "parameters" in cell["metadata"].get("tags", []):
                    scope.update(params)
                if "from agent_ops.core.activity import HistoryEnd, fetch_day" in code:
                    end = scope["HistoryEnd"]

                    def fetch(day, token):
                        if day < "2026-12-15":
                            raise end(day)
                        return by_day.get(day, [])
                    scope["fetch_day"] = fetch

                    class Today(scope["datetime"]):
                        @classmethod
                        def now(cls, tz=None):
                            return cls(2026, 12, 17, 5, 0, tzinfo=tz)
                    scope["datetime"] = Today
                    scope["requests"] = types.SimpleNamespace(
                        get=lambda url, **kw: types.SimpleNamespace(
                            status_code=200, raise_for_status=lambda: None,
                            json=lambda: {"workspaces": [{"id": "w9", "name": "Empty"}, {"id": "nameless"}]} if "workspaces" in url else {
                                "itemEntities": [{"id": "i1", "name": "X", "type": "Report", "workspaceId": "w9"},
                                                  {"id": "i2", "type": "Report", "workspaceId": "w9"}]}),
                        HTTPError=OSError, RequestException=OSError)
        finally:
            sys.path[:] = saved_path
            for k in [k for k in sys.modules if k.startswith("agent_ops")]:
                del sys.modules[k]
            sys.modules.update(saved_modules)

    def table(name):
        return DeltaTable((tmp_path / "Tables" / name).as_posix()).to_pyarrow_table().to_pylist()

    return types.SimpleNamespace(run=run, table=table, db=db)


def test_load_and_transform_end_to_end(fabric, events):
    fabric.run("Load_AgentOps_NB", days=5)
    assert len(fabric.table("bronze_activity_events")) == len(events)
    assert {r["event_date"]: r["events"] for r in fabric.table("bronze_load_log")}["2026-12-17"] == 0

    fabric.run("Load_AgentOps_NB", days=5)  # running again must not duplicate anything
    assert len(fabric.table("bronze_activity_events")) == len(events)
    assert len(fabric.table("bronze_load_log")) == 3

    fabric.run("Transform_AgentOps_NB")
    principals = {r["principal_key"]: r for r in fabric.table("dim_principal")}
    assert set(principals) == {OBJECT_ID, f"{USER}|Power Automate flow"}
    assert principals[OBJECT_ID]["is_verified_agent"] and principals[OBJECT_ID]["display_name"] == "Bot"
    assert sum(r["event_count"] for r in fabric.table("fact_agent_activity_daily")) == len(fabric.table("silver_events"))
    assert fabric.table("unmapped_activities") == []
    assert len([w for w in fabric.db.writes if w[0].startswith("UPDATE dbo.principal_registry SET suggested")]) == 2


def test_transform_twice_and_with_no_data(fabric):
    fabric.run("Load_AgentOps_NB", days=0)  # 17 December has no events
    fabric.run("Transform_AgentOps_NB")
    fabric.run("Transform_AgentOps_NB")
    assert fabric.table("fact_agent_activity_daily") == []
    assert len(fabric.table("dim_date")) == 1


def test_notebooks_wait_for_a_database_that_is_waking_up(fabric, monkeypatch):
    import notebookutils
    attempts, waits = [], []

    def connect(*args):
        attempts.append(args)
        if len(attempts) % 3:
            raise OSError("Login timeout expired")
        return fabric.db
    monkeypatch.setattr(notebookutils.data, "connect_to_artifact", connect)
    monkeypatch.setattr("time.sleep", waits.append)
    fabric.run("Load_AgentOps_NB", days=0)
    fabric.run("Transform_AgentOps_NB")
    assert len(attempts) == 6 and len(waits) == 4


def test_a_database_that_never_answers_still_fails_the_run(fabric, monkeypatch):
    import notebookutils

    def connect(*args):
        raise OSError("Login timeout expired")
    monkeypatch.setattr(notebookutils.data, "connect_to_artifact", connect)
    monkeypatch.setattr("time.sleep", lambda s: None)
    with pytest.raises(OSError, match="Login timeout"):
        fabric.run("Transform_AgentOps_NB")
