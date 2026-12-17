"""Builds and deploys the Fabric app with the Rayfin command line. Optional: the report covers the same numbers."""

import shutil
import subprocess
import sys
from pathlib import Path

from . import resources

FOLDER = Path(".agent-ops/app")
LOG = Path(".agent-ops/app-deploy.log")


class AppSkipped(Exception):
    """The app was not deployed. The message says what to do about it."""


def reason(output):
    """The failure Rayfin printed, without its ids and log paths."""
    lines = [line.strip() for line in output.splitlines()]
    failed = next((n for n, line in enumerate(lines) if line.startswith("❌") or "apply failed" in line), None)
    if failed is None:
        return "Rayfin gave no reason"
    details = [line for line in lines[failed + 1:] if line.startswith("Details:")][:1]
    return ". ".join([lines[failed].lstrip("❌⚠\ufe0f "), *details])


def _run(command, cwd, what):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            stdin=subprocess.DEVNULL)
    with LOG.open("a", encoding="utf-8") as log:
        log.write(f"\n$ {what}\n{result.stdout}\n{result.stderr}\n")
    return result


def deploy(values, workspace_id, log):
    npm, npx = shutil.which("npm"), shutil.which("npx")
    if not npm or not npx:
        raise AppSkipped("The app needs Node.js 22 or later. Install it and run agent-ops init again.")
    resources.render_app(FOLDER, values)
    LOG.write_text("", "utf-8")

    for folder in (FOLDER, FOLDER / "rayfin/functions"):
        if not (folder / "node_modules").exists():
            log("Installing the app's packages")
            if _run([npm, "ci", "--no-fund", "--no-audit"], folder, "npm ci").returncode:
                raise AppSkipped(f"npm could not install the app's packages. See {LOG}.")

    if _run([npx, "rayfin", "login", "status"], FOLDER, "rayfin login status").returncode:
        if not sys.stdin.isatty():
            raise AppSkipped(f"Rayfin is not signed in. Run npx rayfin login in {FOLDER}, then agent-ops init again.")
        log("Rayfin needs its own sign-in")
        if subprocess.run([npx, "rayfin", "login"], cwd=FOLDER, stdout=sys.stderr).returncode:
            raise AppSkipped("The Rayfin sign-in did not finish. Run agent-ops init again.")

    log("Building and deploying the Agent Ops app")
    result = _run([npx, "rayfin", "up", "--workspace-id", workspace_id, "--yes"], FOLDER, "rayfin up")
    if result.returncode or "apply failed" in result.stdout + result.stderr:  # a failed connector still exits 0
        raise AppSkipped(f"{reason(result.stdout + result.stderr)} (full output in {LOG})")
