import re
from pathlib import Path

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
