"""The text of a guided setup, made by running the real wizard against a pretend tenant. Prints JSON: [[kind, text], ...]."""

import builtins
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from agent_ops import app_deploy, installer, wizard  # noqa: E402

out, answers = [], ["1", "y", "3", "", "y", "y", "y"]


class Auth:
    def principal(self):
        return {"kind": "user", "name": "dana@contoso.example"}


class App:
    auth = Auth()

    def __init__(self, auth_method=None, log=None):
        self.log = log

    def check_activity_log(self):
        return 3184

    def workspaces(self):
        usable = ["Data platform", "Finance", "Monitoring", "Operations", "Sales analytics"]
        return ([{"id": n, "displayName": n} for n in usable],
                [({"displayName": "Team notes"}, "no Fabric capacity"), ({"displayName": "Old reports"}, "its capacity is paused")])

    def existing(self, workspace):
        return {"installed": False, "time_zone": None}

    def sign_in_everywhere(self):
        pass

    def use(self, workspace):
        pass

    def init(self, time_zone, app):
        for line in ("Checking access to the activity log", *(f"Creating {n}" for n in (installer.LAKEHOUSE, installer.DATABASE)),
                     "Preparing the registry", *(f"Creating {n}" for n in (installer.LOAD, installer.TRANSFORM, installer.PIPELINE, installer.MODEL, installer.REPORT)),
                     "Building and deploying the Agent Ops app", "Loading the available history (a few minutes)"):
            self.log(line)
        return {"link": "https://app.fabric.microsoft.com/groups/...", "app": "deployed"}

    def candidates(self):
        return [1] * 9


def answer(prompt=""):
    reply = answers.pop(0)
    out.append(["ask", prompt])
    out.append(["type", reply])
    return reply


builtins.input = answer
builtins.print = lambda *a, **k: out.append(["say", " ".join(map(str, a))])
wizard.AgentOps, wizard.command = App, lambda: ".venv\\Scripts\\agent-ops"
wizard.computer_time_zone = lambda: "America/New_York"
wizard.webbrowser.open = lambda url: None
installer.load_state = dict
app_deploy.node_problem = lambda: None
app_deploy.prepare = lambda log: log("Installing the app's packages")
app_deploy.signed_in_as = lambda: "dana@contoso.example"
wizard.run()
io.TextIOWrapper(sys.stdout.buffer, "utf-8").write(json.dumps(out))
