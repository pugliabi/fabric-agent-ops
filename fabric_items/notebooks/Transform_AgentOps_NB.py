# %% [markdown]
# # Transform Agent Ops
# Works out who is behind each event, classifies it, and rebuilds the tables the semantic model reads.
# The logic is in the next cell. It is the same code the unit tests in the repository run against.

# %%
# {{EMBEDDED}}

# %%
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import notebookutils
import pyarrow as pa
import requests
from deltalake import DeltaTable, write_deltalake

from agent_ops.candidates import build_candidates
from agent_ops.core import transform as t
from agent_ops.core.classify import Classifier
from agent_ops.core.identity import AliasResolver, UserAgentMap
from agent_ops.core.patience import patiently

ctx = notebookutils.runtime.context
WORKSPACE, LAKEHOUSE = ctx["defaultLakehouseWorkspaceId"], ctx["defaultLakehouseId"]
ROOT = f"abfss://{WORKSPACE}@onelake.dfs.fabric.microsoft.com/{LAKEHOUSE}/Tables/dbo"


def storage():
    return {"bearer_token": notebookutils.credentials.getToken("storage"), "use_fabric_endpoint": "true"}


def open_table(name):
    return DeltaTable(f"{ROOT}/{name}", storage_options=storage())


def connect():
    database = notebookutils.data.connect_to_artifact("AgentOps_DB", WORKSPACE, "sqldatabase")
    database.query("SELECT COUNT(*) AS n FROM dbo.app_settings")  # some failures only show on first use
    return database


db = patiently(connect)


def query(sql):
    frame = db.query(sql)
    if frame is None:  # no rows
        return []
    return frame.astype(object).where(frame.notna(), None).to_dict("records")


settings = {r["key"]: r["value"] for r in query("SELECT [key], value FROM dbo.app_settings")}
registry = {r["principal_key"]: r for r in query(
    "SELECT principal_key, label, agent_name, owner_upn, tool, mixed FROM dbo.principal_registry")}
overrides = query("SELECT alias_key, principal_key, action FROM dbo.alias_override")

GRAPH_FILE = "/lakehouse/default/Files/agent_ops/graph_principals.json"  # written by the CLI when Graph allows it
graph = json.load(open(GRAPH_FILE, encoding="utf-8")) if os.path.exists(GRAPH_FILE) else []

# %%
resolver = AliasResolver(graph, overrides)
loader_keys = json.loads(settings.get("loader_principals") or "[]")
context = t.Context(
    resolver=resolver,
    ua_map=UserAgentMap.from_csv(MAPS["user_agent_map.csv"]),
    classifier=Classifier.from_csv(MAPS["activity_map.csv"], MAPS["surface_map.csv"]),
    tz=settings.get("time_zone") or "UTC",
    loader=loader_keys and {
            "principals": set(loader_keys), "key": loader_keys[0],
            "items": {i.lower() for i in json.loads(settings.get("installed_items") or "{}").values()}},
)

load_log = open_table("bronze_load_log").to_pyarrow_table().to_pylist()
bronze = open_table("bronze_activity_events")
silver = []
for day in sorted(r["event_date"] for r in load_log):  # one day at a time keeps memory flat
    raw = bronze.to_pyarrow_table(columns=["raw_json"], partitions=[("event_date", "=", day)])
    silver += [row for text in raw["raw_json"].to_pylist() if (row := t.silver_row(json.loads(text), context))]

items = open_table("bronze_items").to_pyarrow_table().sort_by("load_ts").to_pylist()  # latest name wins
fact = t.fact_rows(silver)
today = datetime.now(ZoneInfo(context.tz)).date()
workspaces = t.dim_workspace_rows(silver, items)
candidates = build_candidates(silver, today, graph, {w["workspace_id"]: w["workspace_name"] for w in workspaces})
registry, moves, stale = t.plan_registry(registry, candidates, resolver)
print(f"{len(silver)} non-human events, {len(candidates)} identities, {len(moves)} labels moved")

# %%
# Write suggestions and evidence back. Labels are only ever changed by a person, except for the loader's first one.
cursor = db.cursor() if callable(db.cursor) else db.cursor
for old, new in moves:
    cursor.execute("DELETE FROM dbo.principal_registry WHERE principal_key = ? AND label IS NULL", new)
    cursor.execute("UPDATE dbo.principal_registry SET principal_key = ? WHERE principal_key = ?", new, old)
for key in stale:
    cursor.execute("DELETE FROM dbo.principal_registry WHERE principal_key = ? AND label IS NULL", key)
for c in candidates:
    key, row = c["principal_key"], registry[c["principal_key"]]
    cursor.execute(
        """
        UPDATE dbo.principal_registry SET suggested_label = ?, suggested_reason = ?, evidence = ? WHERE principal_key = ?;
        IF @@ROWCOUNT = 0 INSERT dbo.principal_registry (principal_key, suggested_label, suggested_reason, evidence)
        VALUES (?, ?, ?, ?);
        """,
        c["suggested_label"], c["suggested_reason"], json.dumps(c), key,
        key, c["suggested_label"], c["suggested_reason"], json.dumps(c))
    if c["identity_type"] == "Agent Ops loader":
        cursor.execute(
            "UPDATE dbo.principal_registry SET label = ?, agent_name = ?, verified_by = 'agent-ops', "
            "verified_at = SYSUTCDATETIME() WHERE principal_key = ? AND label IS NULL", row["label"], row["agent_name"], key)
cursor.commit()

# %%
S, I, B, F, D = pa.string(), pa.int64(), pa.bool_(), pa.float64(), pa.date32()
SCHEMAS = {
    "silver_events": [("event_id", S), ("creation_time_utc", S), ("event_date", D), ("event_hour", I),
                      ("principal_key", S), ("alias_key", S), ("identity_type", S), ("client_family", S), ("user_type", I),
                      ("activity", S), ("surface", S), ("action", S), ("via_mcp", B), ("workspace_id", S), ("item_key", S)],
    "fact_agent_activity_daily": [("event_date", D), ("principal_key", S), ("workspace_id", S), ("item_key", S),
                                  ("surface", S), ("action", S), ("event_count", I)],
    "dim_principal": [("principal_key", S), ("display_name", S), ("identity_type", S), ("label", S), ("agent_name", S),
                      ("owner_upn", S), ("tool", S), ("mixed", B), ("is_verified_agent", B), ("name_resolved", B),
                      ("suggested_label", S), ("suggested_reason", S), ("rhythm_score", F), ("events_30d", I),
                      ("first_seen", S), ("last_seen", S), ("aliases", S), ("possible_merges", S)],
    "dim_principal_alias": [("alias_key", S), ("principal_key", S)],
    "dim_workspace": [("workspace_id", S), ("workspace_name", S)],
    "dim_item": [("item_key", S), ("item_name", S), ("item_surface", S)],
    "dim_date": [("date", D), ("is_loaded", B), ("is_last_30_days", B), ("week_start", D), ("month_start", D),
                 ("month_label", S), ("day_name", S)],
    "dim_surface": [("surface", S)],
    "dim_action": [("action", S), ("sort_order", I)],
    "unmapped_activities": [("kind", S), ("value", S), ("event_count", I)],
}
ACTIONS = ["Looked", "Built", "Ran", "Wrote data", "Other"]
principals = [{**p, "aliases": ", ".join(p["aliases"]), "possible_merges": ", ".join(p["possible_merges"])}
              for p in t.dim_principal_rows(candidates, registry)]
rows = {
    "silver_events": silver,
    "fact_agent_activity_daily": fact,
    "dim_principal": principals,
    "dim_principal_alias": t.dim_alias_rows(silver, graph, resolver),
    "dim_workspace": workspaces,
    "dim_item": t.dim_item_rows(silver, items),
    "dim_date": t.dim_date_rows(fact, load_log, context.tz),
    "dim_surface": [{"surface": s} for s in sorted({r["surface"] for r in fact})],
    "dim_action": [{"action": a, "sort_order": n} for n, a in enumerate(ACTIONS)],
    "unmapped_activities": t.unmapped_rows(silver),
}
for name, schema in SCHEMAS.items():
    write_deltalake(f"{ROOT}/{name}", pa.Table.from_pylist(rows[name], schema=pa.schema(schema)), mode="overwrite",
                    engine="pyarrow", schema_mode="overwrite", storage_options=storage())
    open_table(name).vacuum(168, dry_run=False)
    print(f"{name}: {len(rows[name])} rows")

# %%
# Point the semantic model at the new table versions straight away.
model = json.loads(settings.get("installed_items") or "{}").get("AgentOps_SM")
if model:
    r = requests.post(f"https://api.powerbi.com/v1.0/myorg/groups/{WORKSPACE}/datasets/{model}/refreshes", timeout=60,
                      headers={"Authorization": f"Bearer {notebookutils.credentials.getToken('pbi')}"},
                      json={"type": "full", "commitMode": "transactional"})
    print(f"Model refresh: {r.status_code} {r.text[:200]}")
