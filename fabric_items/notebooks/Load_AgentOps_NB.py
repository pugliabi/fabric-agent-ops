# %% [markdown]
# # Load Agent Ops
# Pulls the Fabric activity log and the workspace and item list into the lakehouse.
# Each run re-pulls the last few days, because events can arrive late, and merges on the event ID.

# %% [parameters]
days = 2  # how many days before today to pull; the API keeps about 27

# %%
# {{EMBEDDED}}

# %%
import json
import time
from datetime import datetime, timedelta, timezone

import notebookutils
import pyarrow as pa
import requests
from deltalake import DeltaTable, write_deltalake
from deltalake.exceptions import TableNotFoundError

from agent_ops.core.activity import HistoryEnd, fetch_day
from agent_ops.core.patience import patiently

ctx = notebookutils.runtime.context
WORKSPACE, LAKEHOUSE = ctx["defaultLakehouseWorkspaceId"], ctx["defaultLakehouseId"]
ROOT = f"abfss://{WORKSPACE}@onelake.dfs.fabric.microsoft.com/{LAKEHOUSE}/Tables/dbo"


def storage():
    return {"bearer_token": notebookutils.credentials.getToken("storage"), "use_fabric_endpoint": "true"}


def connect():
    database = notebookutils.data.connect_to_artifact("AgentOps_DB", WORKSPACE, "sqldatabase")
    database.query("SELECT COUNT(*) AS n FROM dbo.app_settings")  # some failures only show on first use
    return database


db = patiently(connect)
settings = {r["key"]: r["value"] for r in db.query("SELECT [key], value FROM dbo.app_settings").to_dict("records")}


def api_token():
    """The pipeline identity's own token, or a service principal whose secret is in Key Vault."""
    if not settings.get("key_vault_url"):
        return notebookutils.credentials.getToken("pbi")
    secret = notebookutils.credentials.getSecret(settings["key_vault_url"], settings["key_vault_secret"])
    r = requests.post(
        f"https://login.microsoftonline.com/{settings['loader_tenant_id']}/oauth2/v2.0/token", timeout=60,
        data={"grant_type": "client_credentials", "client_id": settings["loader_client_id"], "client_secret": secret,
              "scope": "https://analysis.windows.net/powerbi/api/.default"})
    r.raise_for_status()
    return r.json()["access_token"]


def exists(name):
    try:
        DeltaTable(f"{ROOT}/{name}", storage_options=storage())
        return True
    except TableNotFoundError:
        return False


def insert_new(name, rows, schema, predicate, partition_by=None):
    table = pa.Table.from_pylist(rows, schema=schema)
    if not exists(name):
        write_deltalake(f"{ROOT}/{name}", table, partition_by=partition_by, storage_options=storage())
        return len(rows)
    result = (DeltaTable(f"{ROOT}/{name}", storage_options=storage())
              .merge(table, predicate, source_alias="s", target_alias="t")
              .when_not_matched_insert_all().execute())
    return result["num_target_rows_inserted"]


# %%
EVENTS = pa.schema([("event_id", pa.string()), ("creation_time_utc", pa.string()), ("event_date", pa.string()),
                    ("load_ts", pa.string()), ("raw_json", pa.string())])
LOG = pa.schema([("event_date", pa.string()), ("events", pa.int64()), ("loaded_through_utc", pa.string()),
                 ("load_ts", pa.string())])

today = datetime.now(timezone.utc).date()
loaded = []
for back in range(int(days) + 1):  # newest first, so a refusal means everything older is gone too
    day = today - timedelta(days=back)
    started = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    try:
        events = fetch_day(day.isoformat(), api_token)
    except HistoryEnd as e:
        if back == 0:
            raise
        print(f"History ends after {day}: {e}")
        break
    unique = {e["Id"]: e for e in events}
    rows = [{"event_id": i, "creation_time_utc": e["CreationTime"], "event_date": day.isoformat(),
             "load_ts": started.isoformat(), "raw_json": json.dumps(e)} for i, e in unique.items()]
    new = insert_new("bronze_activity_events", rows, EVENTS,
                     f"t.event_date = '{day}' AND t.event_id = s.event_id", ["event_date"]) if rows else 0
    midnight = datetime.combine(day + timedelta(days=1), datetime.min.time())
    log = [{"event_date": day.isoformat(), "events": len(unique), "loaded_through_utc": min(started, midnight).isoformat(),
            "load_ts": started.isoformat()}]
    if exists("bronze_load_log"):
        DeltaTable(f"{ROOT}/bronze_load_log", storage_options=storage()).delete(f"event_date = '{day}'")
    write_deltalake(f"{ROOT}/bronze_load_log", pa.Table.from_pylist(log, schema=LOG), mode="append",
                    storage_options=storage())
    loaded.append(day.isoformat())
    print(f"{day}: {len(unique)} events, {new} new")

# A tenant with no events at all still needs the table to exist.
if not exists("bronze_activity_events"):
    write_deltalake(f"{ROOT}/bronze_activity_events", pa.Table.from_pylist([], schema=EVENTS),
                    partition_by=["event_date"], storage_options=storage())

# %%
FABRIC = "https://api.fabric.microsoft.com/v1"


def pages(url, key):
    while url:
        for wait in (30, 60, None):
            r = requests.get(url, headers={"Authorization": f"Bearer {api_token()}"}, timeout=120)
            if r.status_code != 429 or wait is None:
                break
            time.sleep(wait)  # the admin limit can ask for an hour, which names are not worth
        r.raise_for_status()
        body = r.json()
        yield from body.get(key) or []
        url = body.get("continuationUri")


def all_items():
    """The whole tenant when the identity may use the admin API, otherwise the workspaces it can see."""
    try:
        spaces = {w["id"]: w.get("name") for w in pages(f"{FABRIC}/admin/workspaces", "workspaces")}
        return spaces, [(i["workspaceId"], i["id"], i.get("name"), i.get("type"))
                        for i in pages(f"{FABRIC}/admin/items", "itemEntities") if i.get("workspaceId")]
    except requests.HTTPError as e:
        print(f"Admin item list not available ({e.response.status_code}); using visible workspaces")
    spaces = {w["id"]: w.get("displayName") for w in pages(f"{FABRIC}/workspaces", "value")}
    return spaces, [(w, i["id"], i.get("displayName"), i.get("type"))
                    for w in spaces for i in pages(f"{FABRIC}/workspaces/{w}/items", "value")]


ITEMS = pa.schema([("load_ts", pa.string()), ("workspace_id", pa.string()), ("workspace_name", pa.string()),
                   ("item_id", pa.string()), ("item_name", pa.string()), ("item_type", pa.string())])
load_ts = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0).isoformat()
try:
    spaces, found = all_items()
    rows = [{"load_ts": load_ts, "workspace_id": w, "workspace_name": spaces.get(w), "item_id": i,
             "item_name": n, "item_type": t} for w, i, n, t in found]
    # Workspaces without items still need a name.
    rows += [{"load_ts": load_ts, "workspace_id": w, "workspace_name": n, "item_id": None, "item_name": None,
              "item_type": None} for w, n in spaces.items() if w not in {f[0] for f in found}]
except requests.RequestException as e:  # names are a nicety; never lose a day of events over them
    print(f"Could not list items, keeping earlier names: {e}")
    rows = []
if rows or not exists("bronze_items"):
    write_deltalake(f"{ROOT}/bronze_items", pa.Table.from_pylist(rows, schema=ITEMS), mode="append",
                    storage_options=storage())
print(f"{len(rows)} items listed")

# %%
cutoff = (today - timedelta(days=int(settings.get("retention_days") or 90))).isoformat()
for name, column in (("bronze_activity_events", "event_date"), ("bronze_load_log", "event_date"),
                     ("bronze_items", "load_ts")):
    table = DeltaTable(f"{ROOT}/{name}", storage_options=storage())
    table.delete(f"{column} < '{cutoff}'")
    table.optimize.compact()
    table.vacuum(168, dry_run=False)
print(f"Loaded {len(loaded)} days; keeping events from {cutoff}")
