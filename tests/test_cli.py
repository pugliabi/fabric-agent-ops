import json

import pytest

from agent_ops import cli


class FakeApp:
    def __init__(self):
        self.calls = []

    def verify(self, principal, **kw):
        self.calls.append((principal, kw))
        return {"principal_key": principal, **kw}


@pytest.fixture
def app(monkeypatch):
    fake = FakeApp()
    monkeypatch.setattr(cli, "open_app", lambda args: fake)
    return fake


def test_json_output_is_only_json(app, capsys):
    assert cli.main(["verify", "k", "--label", "Agent", "--name", "Bot", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["name"] == "Bot"


def test_json_flag_works_before_the_command_too(app, capsys):
    assert cli.main(["--json", "verify", "k", "--label", "Agent"]) == 0
    json.loads(capsys.readouterr().out)


def test_errors_are_json_and_exit_one(app, capsys, monkeypatch):
    def fail(*a, **k):
        raise cli.AgentOpsError("nope")
    monkeypatch.setattr(app, "verify", fail)
    assert cli.main(["verify", "k", "--label", "Agent", "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == {"error": "nope"}


def test_unknown_label_is_rejected(app):
    with pytest.raises(SystemExit):
        cli.main(["verify", "k", "--label", "Robot"])


def test_metrics_table_prints_usage_for_one_agent(app, capsys, monkeypatch):
    def metrics(by, period, agent):
        assert (by, period, agent) == (["item"], ["day"], "Bot")
        row = {"Active Agents": 1, "Agent Events": 1234}
        return {"headline": {"Agent Events": 1234}, "trend": {"day": [{"date": "2026-12-01T00:00:00", **row}]},
                "slices": {"item": [{"item_name": "Sales_LH", "item_surface": "Lakehouse", "item_key": "k-1", **row}]}}
    monkeypatch.setattr(app, "metrics", metrics, raising=False)
    assert cli.main(["metrics", "--by", "item", "--period", "day", "--agent", "Bot"]) == 0
    out = capsys.readouterr().out
    assert "Sales_LH" in out and "1,234" in out and "2026-12-01 " in out and "k-1" not in out
