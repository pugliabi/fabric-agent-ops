"""agent-ops setup: asks what it needs, checks it, and creates nothing in Fabric before a yes."""

import os
import shutil
import sys
import webbrowser
from zoneinfo import available_timezones

from . import app_deploy, installer
from .app import AgentOps
from .auth import SignInError, default_method
from .core.activity import NotPermitted

METHODS = {
    "browser": "Browser (opens a Microsoft sign-in page)",
    "azure-cli": "Azure CLI (uses the account from az login)",
    "service-principal": "Service principal (reads AGENT_OPS_TENANT_ID, AGENT_OPS_CLIENT_ID and AGENT_OPS_CLIENT_SECRET)",
}


def heading(number, text):
    print(f"\nStep {number} of 7: {text}")


def ask(question, default=None):
    return input(f"{question}{f' [{default}]' if default else ''}: ").strip() or (default or "")


def yes(question, default):
    while True:
        reply = input(f"{question} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
        if reply in ("", "y", "yes", "n", "no"):
            return default if not reply else reply[0] == "y"
        print("  Please answer y or n.")


def progress(message):
    print(f"  {message}", flush=True)


def computer_time_zone():
    try:
        from tzlocal import get_localzone_name

        return get_localzone_name() or "UTC"
    except Exception:  # only a suggestion, so never a reason to stop
        return "UTC"


def find_time_zone(text):
    """Zones matching a full name, else a city, else any part of a name."""
    wanted, zones = text.strip().lower().replace(" ", "_"), sorted(available_timezones())
    for matches in (lambda z: z == wanted, lambda z: "/" in z and z.rsplit("/", 1)[-1] == wanted, lambda z: wanted in z):
        found = [z for z in zones if matches(z.lower()) and not z.startswith(("posix/", "right/"))]
        if found:
            return found
    return []


def pick_time_zone(default):
    while True:
        found = find_time_zone(ask("Time zone that decides when a day starts and ends (a city works too)", default))
        if len(found) == 1:
            return found[0]
        print("  More than one match: " + ", ".join(found[:8]) if found else
              "  No such time zone. Try a name like America/New_York or Europe/London.")


def pick_sign_in(default):
    """Returns a signed-in app and the name of its account."""
    names = list(METHODS)
    while True:
        for n, name in enumerate(names, 1):
            print(f"  {n}. {METHODS[name]}")
        reply = ask("How do you want to sign in?", str(names.index(default) + 1))
        if reply not in ("1", "2", "3"):
            print("  Please type 1, 2 or 3.")
            continue
        method = names[int(reply) - 1]
        try:
            app = AgentOps(auth_method=method, log=progress)
            if method == "browser":
                print("  Waiting for the sign-in in your browser")
            who = app.auth.principal()
        except SignInError as e:
            print(f"  That did not work: {e}\n")
            continue
        print(f"  Signed in as {who['kind']} {who['name']}")
        if yes("Is this the right account?", True):
            return app, who["name"]
        if method == "browser":
            app.forget_account()
        else:
            print("  Switch account with az login, or choose another way to sign in." if method == "azure-cli" else
                  "  Change the AGENT_OPS_ variables, or choose another way to sign in.")


def pick_workspace(app, last_used):
    """A workspace from the list, or None if there is none to offer."""
    usable, blocked = app.workspaces()
    reasons = {}
    for ws, why in blocked:
        reasons.setdefault(why, []).append(ws["displayName"])
    default = None
    for n, ws in enumerate(usable, 1):
        if ws["id"] == last_used:
            default = str(n)
        print(f"  {n:>3}. {ws['displayName']}{'  (used last time)' if ws['id'] == last_used else ''}")
    if reasons:
        print("\n  These cannot be used:")
        for why, names in reasons.items():
            print(f"    {why}: {', '.join(names)}")
    if not usable:
        return None
    print()
    while True:
        reply = ask("Which workspace? Type a number or a name", default)
        if reply.isdigit() and 1 <= int(reply) <= len(usable):
            return usable[int(reply) - 1]
        names = [(ws, ws["displayName"].lower()) for ws in usable]
        found = [ws for ws, name in names if name == reply.lower()] or \
                [ws for ws, name in names if reply and reply.lower() in name]
        if len(found) == 1:
            return found[0]
        if found:
            print("  More than one match: " + ", ".join(f"{usable.index(ws) + 1}. {ws['displayName']}" for ws in found))
        else:
            print(f"  Please type a number from 1 to {len(usable)}, or part of a name from the list.")


def sign_in_app_tool(account, is_user):
    """Get Rayfin, which deploys the app and has its own sign-in, ready. False means go on without the app."""
    try:
        app_deploy.prepare(progress)
        current = app_deploy.signed_in_as()
        if current not in (None, app_deploy.UNNAMED) and is_user and current.lower() != account.lower():
            print(f"  The tool that deploys the app is signed in as {current}, not {account}.")
            if yes("Sign it in again?", True):
                current = None
        if not current:
            print("  The tool that deploys the app (Rayfin) needs its own sign-in. Use the same account.")
            app_deploy.sign_in()
            current = app_deploy.signed_in_as()
        print(f"  App sign-in: {current or 'done'}")
        return True
    except app_deploy.AppSkipped as e:
        print(f"  {e}")
        return False


def command():
    """How to type agent-ops on this computer: install.py puts it in a folder that is not on the PATH."""
    if shutil.which("agent-ops"):
        return "agent-ops"
    return os.path.join(".venv", "Scripts" if os.name == "nt" else "bin", "agent-ops")


def run(auth_method=None):
    state = installer.load_state()
    print("Agent Ops for Fabric: setup\n"
          "This asks a few questions, then builds Agent Ops in a workspace you choose.\n"
          "Nothing is created in Fabric until you confirm in step 6. Press Ctrl+C to stop.")

    heading(1, "check this computer")
    problem = app_deploy.node_problem()
    if problem:
        print(f"  {problem}\n  Without it you get the Power BI report, which shows the same numbers, but not the app.\n"
              "  To get the app, install Node.js from https://nodejs.org and start setup again.")
        if not yes("Continue without the app?", False):
            print("Nothing was created.")
            return 1
    else:
        print("  Everything needed is installed.")

    heading(2, "sign in")
    app, account = pick_sign_in(auth_method or default_method(state.get("auth")))

    heading(3, "check permission to read the activity log")
    try:
        print(f"  OK: {app.check_activity_log():,} events yesterday")
    except NotPermitted as e:
        print(f"  {e}\n  Nothing was created. Fix this, or start setup again with another account.")
        return 1

    heading(4, "choose a workspace")
    workspace = pick_workspace(app, state.get("workspace_id"))
    if not workspace:
        print("  This account has no workspace that can hold Agent Ops. Create a workspace at https://app.fabric.microsoft.com,\n"
              "  assign it a Fabric capacity (F, P or trial) in its settings, and start setup again. Nothing was created.")
        return 1
    existing = app.existing(workspace)
    if existing["installed"]:
        print(f"  Agent Ops is already in {workspace['displayName']}. Setup will update and repair it, and keep your labels.")

    heading(5, "options")
    zone = pick_time_zone(existing["time_zone"] or computer_time_zone())
    with_app = not problem and yes("Install the Fabric app as well as the Power BI report?", True)

    heading(6, "confirm")
    print(f"  Account    {account}\n  Workspace  {workspace['displayName']}\n  Time zone  {zone}\n"
          f"  {'Updates' if existing['installed'] else 'Creates'}    a lakehouse, a SQL database, two notebooks, a pipeline, a semantic model, a report"
          f"{' and the Fabric app' if with_app else ''}\n"
          "  Schedules  one load a day at 06:00 UTC, run as this account\n"
          "  Uses       some of the workspace's Fabric capacity")
    if not yes("Go ahead?", False):
        print("Nothing was created.")
        return 1

    heading(7, "install")
    app.sign_in_everywhere()
    if with_app and not sign_in_app_tool(account, app.auth.principal()["kind"] == "user"):
        if not yes("Continue with the report only? You can add the app later by running setup again.", True):
            print("Nothing was created.")
            return 1
        with_app = False
    print("  All questions are answered. The rest takes about five minutes and needs nothing from you.")
    app.use(workspace)
    result = app.init(time_zone=zone, app=with_app)

    waiting, tool = len(app.candidates()), command()
    print(f"\nDone. Agent Ops is in {workspace['displayName']}.\n  {result['link']}")
    if with_app and result["app"] != "deployed":
        print(f"  The app was not deployed, so that link opens the report. {result['app']}")
    print(f"\nNext: say which identities are agents. {waiting} {'is' if waiting == 1 else 'are'} waiting for a label,\n"
          "and the dashboard counts only what you have labelled.\n"
          f"  In the app:   open Review identities, label them, then press Save and refresh\n"
          f"  Or type here: {tool} candidates\n\n"
          f"Run commands from this folder. To check the install at any time: {tool} doctor")
    if yes("Open it in your browser now?", True):
        webbrowser.open(result["link"])
    return 0
