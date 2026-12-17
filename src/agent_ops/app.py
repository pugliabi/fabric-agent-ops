"""What each command does. Every method returns plain data, so the CLI can print it as text or JSON."""

import json
import time
from datetime import datetime, timedelta, timezone

from . import graph_client, installer
from .app_deploy import AppSkipped
from .auth import GRAPH, POWER_BI, SQL, STORAGE, Auth, SignInError, forget_account
from .core.activity import PERMISSION_HELP, ActivityApiError, NotPermitted, fetch_day
from .core.identity import normalize_user_id
from .fabric_client import FabricClient, FabricError
from .installer import Installer, InstallError, find_workspace, load_state, save_state
from .metrics import read_metrics
from .registry import Registry, find_principal

BACKFILL_DAYS = 27  # the activity API refuses anything older
GRAPH_FILE = "agent_ops/graph_principals.json"


class AgentOps:
    def __init__(self, workspace=None, auth_method=None, log=lambda message: None):
        self.log, self.auth = log, Auth(auth_method, load_state().get("auth"))
        self.client = FabricClient(self.auth, log)
        self._workspace_arg, self._installer, self._registry = workspace, None, None

    # -- shared pieces

    @property
    def installer(self):
        if self._installer is None:
            state = load_state()
            target = self._workspace_arg or state.get("workspace_id")
            if not target:
                raise InstallError("Nothing is installed from this folder. Run agent-ops setup to be guided through "
                                   "it, or agent-ops init --workspace <name>.")
            self._installer = Installer(self.client, find_workspace(self.client, target), state)
            self._installer.locate()
        return self._installer

    @property
    def registry(self):
        if self._registry is None:
            if installer.DATABASE not in self.installer.items:
                raise InstallError(f"{installer.DATABASE} does not exist in this workspace. Run agent-ops init.")
            self._registry = Registry(self.auth, *self.installer.database_address())
        return self._registry

    def _refresh_graph(self):
        """Store names and aliases for the Transform notebook, which cannot call Graph itself."""
        try:
            principals = graph_client.fetch_principals(self.client)
            known = {p["object_id"] for p in principals} | {p["app_id"] for p in principals}
            aliases = {a for r in self.registry.principals() for a in (r["evidence"] or {}).get("aliases", [])}
            unknown = sorted(a for a in aliases if normalize_user_id(a)[0] == "principal" and a not in known)
            people = graph_client.fetch_people(self.client, unknown) if unknown else []
        except (FabricError, SignInError) as e:
            if isinstance(e, FabricError) and e.status not in (401, 403):
                raise
            self.log("Microsoft Graph is not available to this identity: names stay unresolved and merges manual")
            return None
        self.client.upload(self.installer.workspace_id, self.installer.items[installer.LAKEHOUSE], GRAPH_FILE,
                           json.dumps(principals + people))
        return {"principals": len(principals), "people": len(people)}

    def check_activity_log(self):
        """The number of events yesterday. Raises NotPermitted without access."""
        day = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
        return len(fetch_day(day, lambda: self.auth.token(POWER_BI)))

    # -- what setup asks about

    def forget_account(self):
        forget_account()

    def sign_in_everywhere(self):
        """Ask for every token now, so no sign-in page appears halfway through the install."""
        for scope in (STORAGE, SQL):
            self.auth.token(scope)
        try:
            self.auth.token(GRAPH)
        except SignInError:
            pass  # optional; init says what is lost without it

    def workspaces(self):
        """Workspaces this identity can create items in: the usable ones, and (workspace, reason) for the rest."""
        capacities = {c["id"]: c for c in self.client.list("/capacities")}
        usable, blocked = [], []
        for ws in self.client.list("/workspaces?roles=Admin,Member,Contributor"):
            if ws["type"] != "Workspace":
                continue
            capacity = capacities.get(ws.get("capacityId"), {})  # absent when the identity may not see it
            sku = capacity.get("sku", "")
            if not ws.get("capacityId"):
                blocked.append((ws, "no Fabric capacity"))
            elif sku.startswith("PP"):
                blocked.append((ws, "Premium Per User, which cannot hold Fabric items"))
            elif sku and not sku.startswith(("F", "P")):
                blocked.append((ws, f"its capacity ({sku}) cannot hold Fabric items"))
            elif capacity.get("state", "Active") != "Active":
                blocked.append((ws, "its capacity is paused"))
            else:
                usable.append(ws)
        usable.sort(key=lambda ws: ws["displayName"].lower())
        return usable, blocked

    def existing(self, workspace):
        """Whether Agent Ops is in this workspace already, and the time zone it uses. Changes nothing."""
        base = f"/workspaces/{workspace['id']}"
        items = {(i["type"], i["displayName"]): i["id"] for i in self.client.list(f"{base}/items")}
        found = {name for name, kind in installer.TYPES.items() if (kind, name) in items}
        zone = None
        if installer.DATABASE in found:
            self.log("Reading the settings of the install that is already there")
            try:
                p = self.client.get(f"{base}/sqlDatabases/{items['SQLDatabase', installer.DATABASE]}")["properties"]
                zone = Registry(self.auth, p["serverFqdn"], p["databaseName"]).settings().get("time_zone")
            except Exception as e:  # a half-finished install has no settings yet; setup then suggests a zone and asks
                self.log(f"Could not read them: {str(e)[:150]}")
        return {"installed": bool(found), "time_zone": zone}

    def use(self, workspace):
        self._workspace_arg, self._installer, self._registry = workspace["id"], None, None

    # -- commands

    def init(self, time_zone=None, retention_days=None, backfill=True, app=True):
        started = time.time()
        self.log("Checking access to the activity log")
        self.check_activity_log()
        inst = self.installer
        ws = self.client.get(f"/workspaces/{inst.workspace_id}")
        if not ws.get("capacityId"):
            raise InstallError(f"Workspace '{ws['displayName']}' has no Fabric capacity. Assign one in its settings.")
        inst.state["auth"] = self.auth.method  # later commands sign in the same way
        save_state(inst.state)
        inst.storage()
        self.log("Preparing the registry")
        self.registry.create_tables()
        settings = self.registry.settings()
        inst.notebooks_and_pipeline()
        inst.model()
        inst.report()
        principal = self.auth.principal()
        self.registry.save_settings({
            "workspace_id": inst.workspace_id,
            "installed_items": json.dumps(inst.items),
            "loader_principals": json.dumps(principal["keys"]),
            "time_zone": time_zone or settings.get("time_zone") or "UTC",
            "retention_days": str(retention_days or settings.get("retention_days") or 90),
        })
        named = self._refresh_graph()
        inst.schedule(datetime.now(timezone.utc).date().isoformat())
        result = {"workspace": ws["displayName"], "items": dict(inst.items), "names_from_graph": named,
                  "app": "not requested"}
        if app:
            try:
                inst.app()
                result["app"] = "deployed"
                result["items"] = dict(inst.items)
                self.registry.save_settings({"installed_items": json.dumps(inst.items)})
            except AppSkipped as e:
                self.log(str(e))
                result["app"] = f"skipped: {e}"
        place, item = ("appbackends", installer.APP) if installer.APP in inst.items else ("reports", installer.REPORT)
        result["link"] = f"https://app.fabric.microsoft.com/groups/{inst.workspace_id}/{place}/{inst.items[item]}"
        if backfill:
            first = settings.get("backfilled") != "true"
            self.log(f"Loading {'the available history' if first else 'recent days'} (a few minutes)")
            result["run"] = inst.run_pipeline(BACKFILL_DAYS if first else 2)
            self.registry.save_settings({"backfilled": "true"})
            # The first load reveals GUIDs that are really people. Name them without waiting a day.
            if named and (self._refresh_graph() or {}).get("people", 0) > named["people"]:
                self.log("Adding the names of people behind scheduled jobs")
                inst.run_transform()
        result["seconds"] = round(time.time() - started)
        return result

    def doctor(self):
        checks = []

        def check(name, test, fix):
            try:
                checks.append({"check": name, "status": "ok", "detail": test(), "fix": None})
                return True
            except NotPermitted:
                checks.append({"check": name, "status": "fail", "detail": "Refused", "fix": PERMISSION_HELP})
            except Exception as e:  # a health check reports every failure rather than stopping at the first
                checks.append({"check": name, "status": "fail", "detail": str(e)[:300], "fix": fix})
            return False

        check("Sign-in", lambda: "{kind} {name}".format(**self.auth.principal()), "Sign in again, or check AGENT_OPS_*")
        check("Activity log", lambda: f"{self.check_activity_log()} events yesterday", "Try again later")
        try:
            count = len(graph_client.fetch_principals(self.client))
            checks.append({"check": "Microsoft Graph (optional)", "status": "ok", "detail": f"{count} principals", "fix": None})
        except Exception as e:
            checks.append({"check": "Microsoft Graph (optional)", "status": "warn", "detail": str(e)[:200],
                           "fix": "Grant Application.Read.All with admin consent to get names and automatic merging"})
        if not check("Workspace", lambda: self.installer.state["workspace_name"], "Pass --workspace, or run init"):
            return {"ok": False, "checks": checks}

        def capacity():
            ws = self.client.get(f"/workspaces/{self.installer.workspace_id}")
            if not ws.get("capacityId"):
                raise InstallError("No capacity assigned")
            return "Assigned"

        def items():
            missing = [n for n in installer.TYPES if n not in self.installer.items and n != installer.APP]
            if missing:
                raise InstallError(f"Missing: {', '.join(missing)}")
            return f"{len(self.installer.items)} present"

        def last_run():
            jobs = self.client.list(f"/workspaces/{self.installer.workspace_id}/items/"
                                    f"{self.installer.items[installer.PIPELINE]}/jobs/instances")
            if not jobs:
                raise InstallError("It has never run")
            latest = max(jobs, key=lambda j: j.get("startTimeUtc") or "")
            if latest["status"] == "Failed":
                raise InstallError(f"Failed at {latest.get('endTimeUtc')}: "
                                   f"{(latest.get('failureReason') or {}).get('message')}")
            return f"{latest['status']} at {latest.get('endTimeUtc') or latest.get('startTimeUtc')} UTC"

        def registry():
            rows = self.registry.principals()
            return f"{len(rows)} identities, {sum(not r['label'] for r in rows)} unreviewed"

        check("Capacity", capacity, "Assign a Fabric capacity in the workspace settings")
        check("Items", items, "Run agent-ops init again; it repairs what is missing")
        if installer.APP not in self.installer.items:
            checks.append({"check": "Agent Ops app (optional)", "status": "warn", "detail": "Not deployed",
                           "fix": "Run agent-ops init again; it says what is missing"})
        check("Registry", registry, "Run agent-ops init again")
        check("Last pipeline run", last_run, "Open AgentOps_Daily_PL in Fabric to see the error, then agent-ops refresh")
        return {"ok": all(c["status"] != "fail" for c in checks), "checks": checks}

    def refresh(self, days=2):
        self._refresh_graph()
        self.log("Running AgentOps_Daily_PL (a few minutes)")
        return self.installer.run_pipeline(days)

    def candidates(self, include_all=False):
        rows = self.registry.principals()
        return [r for r in rows if include_all or not r["label"]]

    def verify(self, principal, label, name=None, owner=None, tool=None):
        return self.registry.verify(principal, label, self.auth.principal()["name"], name, owner, tool)

    def merge(self, alias, principal):
        target = find_principal(self.registry.principals(), principal)["principal_key"]
        if alias.strip().lower() == target:
            raise InstallError("Those are already the same identity")
        return self.registry.override(alias, target, "merge")

    def split(self, alias):
        return self.registry.override(alias, alias.strip().lower(), "split")

    def metrics(self, by=(), period=(), agent=None):
        inst = self.installer
        if installer.MODEL not in inst.items:
            raise InstallError(f"{installer.MODEL} does not exist in this workspace. Run agent-ops init.")
        key = find_principal(self.registry.principals(), agent)["principal_key"] if agent else None
        return read_metrics(lambda dax: self.client.dax(inst.workspace_id, inst.items[installer.MODEL], dax), by, period, key)

    def uninstall(self):
        return {"removed": self.installer.uninstall()}


ERRORS = (InstallError, SignInError, FabricError, ActivityApiError, ValueError)
