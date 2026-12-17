import json
import os
from pathlib import Path

import pytest

from agent_ops.core.classify import Classifier
from agent_ops.core.identity import UserAgentMap

# pyarrow's default allocator reserves large blocks up front and fails on a machine short of commit memory.
os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")

ROOT = Path(__file__).resolve().parents[1]

# Aliases of the one service principal in the fixture (see tests/fixtures/README.md).
APP_ID = "fc132d0d-113d-417d-b0cb-c97d0fef7928"
OBJECT_ID = "907a70c3-1012-4037-b64c-e4228c38fb29"
USER = "person@example.com"


@pytest.fixture(scope="session")
def events():
    return json.loads((ROOT / "tests/fixtures/sample_activity_events.json").read_text("utf-8"))


@pytest.fixture(scope="session")
def ua_map():
    return UserAgentMap.from_csv((ROOT / "maps/user_agent_map.csv").read_text("utf-8"))


@pytest.fixture(scope="session")
def classifier():
    return Classifier.from_csv(
        (ROOT / "maps/activity_map.csv").read_text("utf-8"),
        (ROOT / "maps/surface_map.csv").read_text("utf-8"),
    )


@pytest.fixture
def graph():
    return [{"object_id": OBJECT_ID, "app_id": APP_ID, "display_name": "Example SP", "is_agent_identity": False}]
