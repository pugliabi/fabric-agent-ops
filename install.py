"""Start here: python install.py

Puts Agent Ops in a private Python environment (.venv in this folder), then starts the guided setup.
Safe to run again, for example after downloading a newer version. Uses only the standard library.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(ROOT, ".venv")
BIN = os.path.join(VENV, "Scripts" if os.name == "nt" else "bin")
PYTHON = os.path.join(BIN, "python.exe" if os.name == "nt" else "python")


def step(command, problem):
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        sys.exit("%s\n\n%s" % (result.stdout.decode("utf-8", "replace").strip()[-3000:], problem))


def main():
    if sys.version_info < (3, 11):
        sys.exit("Agent Ops needs Python 3.11 or later, and this is Python %d.%d.\n"
                 "Install a newer one from https://www.python.org/downloads/ and run install.py with it."
                 % sys.version_info[:2])
    if not os.path.exists(PYTHON):
        print("Creating a private Python environment in .venv", flush=True)
        step([sys.executable, "-m", "venv", VENV],
             "Python could not create the environment. On Debian or Ubuntu, run: sudo apt install python3-venv")
    if subprocess.run([PYTHON, "-m", "pip", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        step([PYTHON, "-m", "ensurepip"], "The environment in .venv has no pip. Delete the .venv folder and try again.")
    print("Installing Agent Ops (about a minute the first time)", flush=True)
    step([PYTHON, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "."],
         "The install failed. The lines above say why; a missing internet connection or a proxy is the usual cause.")
    print(flush=True)
    # The state of the install lives in .agent-ops in the current folder, so always start from this one.
    try:
        return subprocess.run([PYTHON, "-m", "agent_ops.cli", "setup"] + sys.argv[1:], cwd=ROOT).returncode
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
