"""Builds and deploys the Fabric app with the Rayfin command line. Optional: the report covers the same numbers."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import resources

FOLDER = Path(".agent-ops/app")
LOG = Path(".agent-ops/app-deploy.log")
NODE = 22
UNNAMED = "an account it did not name"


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


def node_problem():
    """What is wrong with Node.js on this computer, or None."""
    node = shutil.which("node")
    if not node or not shutil.which("npm") or not shutil.which("npx"):
        return f"The app needs Node.js {NODE} or later, which is not installed."
    version = subprocess.run([node, "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    major = version.lstrip("v").split(".")[0]
    if major.isdigit() and int(major) < NODE:
        return f"The app needs Node.js {NODE} or later. This computer has {version}."
    return None


def prepare(log):
    """Install the app's packages, which include Rayfin."""
    npm = shutil.which("npm")
    resources.copy_app_packages(FOLDER)
    LOG.write_text("", "utf-8")
    for folder in (FOLDER, FOLDER / "rayfin/functions"):
        if not (folder / "node_modules").exists():
            log("Installing the app's packages")
            if _run([npm, "ci", "--no-fund", "--no-audit"], folder, "npm ci").returncode:
                raise AppSkipped(f"npm could not install the app's packages. See {LOG}.")


def signed_in_as():
    """The account Rayfin will deploy with, or None."""
    result = _run([shutil.which("npx"), "rayfin", "login", "status"], FOLDER, "rayfin login status")
    if result.returncode:
        return None
    user = re.search(r"^\s*User:\s*(\S+)", result.stdout + "\n" + result.stderr, re.MULTILINE)
    return user.group(1) if user else UNNAMED


def sign_in():
    if subprocess.run([shutil.which("npx"), "rayfin", "login"], cwd=FOLDER, stdout=sys.stderr).returncode:
        raise AppSkipped("The Rayfin sign-in did not finish. Run agent-ops init again.")


def deploy(values, workspace_id, log):
    problem = node_problem()
    if problem:
        raise AppSkipped(f"{problem} Install it and run agent-ops init again.")
    prepare(log)
    resources.render_app(FOLDER, values)
    if not signed_in_as():
        if not sys.stdin.isatty():
            raise AppSkipped(f"Rayfin is not signed in. Run npx rayfin login in {FOLDER}, then agent-ops init again.")
        log("Rayfin needs its own sign-in")
        sign_in()

    log("Building and deploying the Agent Ops app")
    result = _run([shutil.which("npx"), "rayfin", "up", "--workspace-id", workspace_id, "--yes"], FOLDER, "rayfin up")
    if result.returncode or "apply failed" in result.stdout + result.stderr:  # a failed connector still exits 0
        raise AppSkipped(f"{reason(result.stdout + result.stderr)} (full output in {LOG})")
