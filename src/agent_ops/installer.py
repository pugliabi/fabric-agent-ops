"""Creates, repairs and removes the Fabric items."""

import base64
import json
import time
from pathlib import Path

from . import app_deploy, resources
from .fabric_client import FabricError, definition

LAKEHOUSE, DATABASE = "AgentOps_LH", "AgentOps_DB"
LOAD, TRANSFORM, PIPELINE = "Load_AgentOps_NB", "Transform_AgentOps_NB", "AgentOps_Daily_PL"
MODEL, REPORT, APP = "AgentOps_SM", "AgentOps_Report", "Agent Ops"

# Creation order. Uninstall goes the other way.
TYPES = {LAKEHOUSE: "Lakehouse", DATABASE: "SQLDatabase", LOAD: "Notebook", TRANSFORM: "Notebook",
         PIPELINE: "DataPipeline", MODEL: "SemanticModel", REPORT: "Report", APP: "AppBackend"}
STATE = Path(".agent-ops/state.json")


class InstallError(Exception):
    pass


def load_state():
    return json.loads(STATE.read_text("utf-8")) if STATE.exists() else {}


def save_state(state):
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), "utf-8")


def find_workspace(client, name_or_id):
    wanted = name_or_id.strip().lower()
    for ws in client.list("/workspaces"):
        if wanted in (ws["id"].lower(), ws["displayName"].lower()):
            return ws
    raise InstallError(f"No workspace named '{name_or_id}' is visible to this identity. Create it, or ask for access.")


class Installer:
    def __init__(self, client, workspace, state):
        self.client, self.workspace_id, self.state = client, workspace["id"], state
        if state.get("workspace_id") != self.workspace_id:
            state.clear()
            state.update(workspace_id=self.workspace_id, workspace_name=workspace["displayName"], items={})
        self.items = state["items"]

    def locate(self):
        """Drop recorded IDs that no longer exist, and pick up items this machine has no record of."""
        present = {i["id"]: i for i in self.client.list(f"/workspaces/{self.workspace_id}/items")}
        by_name = {(i["type"], i["displayName"]): i["id"] for i in present.values()}
        for name, kind in TYPES.items():
            if self.items.get(name) not in present:
                self.items.pop(name, None)
            if name not in self.items and (kind, name) in by_name:
                self.items[name] = by_name[kind, name]
        save_state(self.state)
        return self.items

    def ensure(self, name, parts=None, fmt=None, payload=None):
        """Create the item, or update its definition in place. Returns its ID."""
        kind, base = TYPES[name], f"/workspaces/{self.workspace_id}"
        if name in self.items:
            if parts:
                self.client.log(f"Updating {name}")
                self.client.operation("POST", f"{base}/items/{self.items[name]}/updateDefinition",
                                      {"definition": definition(parts, fmt)})
            return self.items[name]
        self.client.log(f"Creating {name}")
        body = {"displayName": name, "type": kind}
        if parts:
            body["definition"] = definition(parts, fmt)
        if payload:
            body["creationPayload"] = payload
        created = self._create(f"{base}/items", body)
        self.items[name] = created.get("id") or next(
            i["id"] for i in self.client.list(f"{base}/items") if (i["type"], i["displayName"]) == (kind, name))
        save_state(self.state)  # after every item, so a failed install can be resumed or removed
        return self.items[name]

    def _create(self, url, body, minutes=15):
        """Fabric keeps a deleted item's name for some minutes, which a reinstall runs straight into."""
        for attempt in range(minutes * 2):
            try:
                return self.client.operation("POST", url, body)
            except FabricError as e:
                if e.code != "ItemDisplayNameNotAvailableYet" or attempt == minutes * 2 - 1:
                    raise
                if attempt == 0:
                    self.client.log(f"Waiting for Fabric to release the name {body['displayName']} (a few minutes)")
                time.sleep(30)

    def storage(self):
        """The lakehouse and the database, which everything else refers to."""
        self.ensure(LAKEHOUSE, payload={"enableSchemas": True})
        self.ensure(DATABASE)

    def database_address(self):
        p = self.client.get(f"/workspaces/{self.workspace_id}/sqlDatabases/{self.items[DATABASE]}")["properties"]
        return p["serverFqdn"], p["databaseName"]

    def notebooks_and_pipeline(self):
        lakehouse = {"name": LAKEHOUSE, "id": self.items[LAKEHOUSE], "workspace_id": self.workspace_id}
        for name in (LOAD, TRANSFORM):
            self.ensure(name, {"notebook-content.ipynb": resources.render_notebook(name, lakehouse)}, "ipynb")
        self.ensure(PIPELINE, {"pipeline-content.json": resources.render_text(
            "pipeline/AgentOps_Daily_PL.json",
            {"WORKSPACE_ID": self.workspace_id, "LOAD_NOTEBOOK_ID": self.items[LOAD],
             "TRANSFORM_NOTEBOOK_ID": self.items[TRANSFORM]})})

    def model(self):
        self.ensure(MODEL, resources.render_folder(
            "semantic_model", {"WORKSPACE_ID": self.workspace_id, "LAKEHOUSE_ID": self.items[LAKEHOUSE]}))

    def report(self):
        self.ensure(REPORT, resources.render_folder("report", {"SEMANTIC_MODEL_ID": self.items[MODEL]}))

    def _restore_app(self):
        """Bring back an app that uninstall removed. Fabric will not create a second one under that name."""
        base = f"/workspaces/{self.workspace_id}"
        removed = [i for i in self.client.list(f"{base}/recoverableItems")
                   if i["type"] == TYPES[APP] and i["displayName"].startswith(f"{APP} removed ")]
        if removed:
            latest = max(removed, key=lambda i: i["displayName"])
            self.client.log("Restoring the app from the earlier install")
            self.client.operation("POST", f"{base}/recoverableItems/{latest['id']}/recover")
            self.client.request("PATCH", f"{base}/items/{latest['id']}", json={"displayName": APP})
            self._repoint_app_database()

    def _repoint_app_database(self):
        """A restored app is still connected to the database that was deleted with it, and refuses a second one."""
        base = f"/workspaces/{self.workspace_id}/items"
        for item in self.client.list(base):
            if (item["type"], item["displayName"]) != ("GraphQLApi", "Agent_Ops_gql"):
                continue
            found = self.client.operation("POST", f"{base}/{item['id']}/getDefinition")["definition"]["parts"]
            part = next(p for p in found if p["path"] == "graphql-definition.json")
            api = json.loads(base64.b64decode(part["payload"]))
            for source in api.get("datasources", []):
                source["sourceItemId"] = self.items[DATABASE]
            self.client.operation("POST", f"{base}/{item['id']}/updateDefinition",
                                  {"definition": definition({part["path"]: json.dumps(api)})})

    def app(self):
        if APP not in self.items:
            try:
                self._restore_app()
            except FabricError as e:  # deploying may still work, and reports its own reason if not
                self.client.log(f"Could not restore the earlier app: {e}")
        app_deploy.deploy({"WORKSPACE_ID": self.workspace_id, "DATABASE_ID": self.items[DATABASE],
                           "SEMANTIC_MODEL_ID": self.items[MODEL], "PIPELINE_ID": self.items[PIPELINE]},
                          self.workspace_id, self.client.log)
        self.locate()  # Rayfin creates the item, so look up its ID

    def schedule(self, start, time_of_day="06:00"):
        """One daily schedule, in UTC. Leaves an existing one alone, so a person can change it."""
        url = f"/workspaces/{self.workspace_id}/items/{self.items[PIPELINE]}/jobs/Pipeline/schedules"
        if self.client.list(url):
            return
        self.client.request("POST", url, json={"enabled": True, "configuration": {
            "type": "Daily", "times": [time_of_day], "localTimeZoneId": "UTC",
            "startDateTime": f"{start}T00:00:00", "endDateTime": "2099-12-31T00:00:00"}})

    def run_pipeline(self, days):
        job = self.client.run_job(self.workspace_id, self.items[PIPELINE], "Pipeline", {"days": days})
        if job["status"] != "Completed":
            reason = (job.get("failureReason") or {}).get("message") or job["status"]
            raise InstallError(f"The pipeline run ended as {job['status']}: {reason}")
        return {"status": job["status"], "started": job.get("startTimeUtc"), "ended": job.get("endTimeUtc")}

    def run_transform(self):
        job = self.client.run_job(self.workspace_id, self.items[TRANSFORM], "RunNotebook")
        if job["status"] != "Completed":
            raise InstallError(f"{TRANSFORM} ended as {job['status']}: {job.get('failureReason')}")

    def uninstall(self):
        removed = []
        for name in reversed(TYPES):
            if name in self.items:
                self.client.log(f"Removing {name}")
                url = f"/workspaces/{self.workspace_id}/items/{self.items[name]}"
                try:
                    if name == APP:  # a deleted app keeps its name for days, which would block the next install
                        self.client.request("PATCH", url, json={"displayName": f"{APP} removed {int(time.time())}"})
                    self.client.request("DELETE", url)
                except FabricError as e:
                    if e.status != 404:
                        raise
                del self.items[name]
                save_state(self.state)
                removed.append(name)
        STATE.unlink(missing_ok=True)
        return removed
