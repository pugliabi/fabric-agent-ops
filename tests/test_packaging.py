import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {"00000000-0000-0000-0000-000000000000"}


def test_shipped_files_contain_no_real_ids_or_addresses():
    """Anything under these folders ends up in the wheel, whether or not git ignores it."""
    found = []
    for folder in ("src", "maps", "fabric_items", "app/src", "app/rayfin/connectors", "app/rayfin/functions/src"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix not in (".pyc",) and "node_modules" not in path.parts:
                text = path.read_text("utf-8", errors="ignore")
                ids = set(re.findall(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", text)) - ALLOWED
                if ids or re.search(r"database\.fabric\.microsoft\.com|pk-[A-Za-z0-9]{8}", text):
                    found.append(str(path.relative_to(ROOT)))
    assert found == []


def test_every_packaged_file_is_in_git():
    """An ignored file builds fine here and breaks the install from a fresh clone."""
    if not shutil.which("git") or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    config = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    included = config["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert [p for p in included if not any(t == p or t.startswith(p + "/") for t in tracked)] == []
