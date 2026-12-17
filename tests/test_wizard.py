"""The guided setup: what it asks, in which order, and what it refuses to do before a yes."""

import builtins

import pytest

from agent_ops import app_deploy, cli, wizard
from agent_ops.auth import SignInError
from agent_ops.core.activity import NotPermitted

SALES = {"id": "w1", "displayName": "Sales"}
FINANCE = {"id": "w2", "displayName": "Finance"}
FINANCE_TEST = {"id": "w3", "displayName": "Finance Test"}


class FakeAuth:
    def __init__(self, method):
        self.method, self.name = method, "me@example.com"

    def principal(self):
        return {"kind": "user", "name": self.name, "keys": [self.name]}


class FakeApp:
    """Records the order of everything that touches Fabric."""
    calls, usable, blocked, zone, installed = [], [], [], None, False
    denied, bad_methods = False, ()

    def __init__(self, workspace=None, auth_method=None, log=None):
        if auth_method in self.bad_methods:
            raise SignInError("no good")
        self.auth = FakeAuth(auth_method)
        self.calls.append(("sign in", auth_method))

    def forget_account(self):
        self.calls.append("forget")

    def check_activity_log(self):
        self.calls.append("activity")
        if self.denied:
            raise NotPermitted("turn on the setting")
        return 5

    def workspaces(self):
        return self.usable, self.blocked

    def existing(self, workspace):
        return {"installed": self.installed, "time_zone": self.zone}

    def sign_in_everywhere(self):
        self.calls.append("all sign-ins")

    def use(self, workspace):
        self.calls.append(("use", workspace["id"]))

    def init(self, time_zone, app):
        self.calls.append(("init", time_zone, app))
        return {"link": "https://example.com/app", "app": "deployed" if app else "not requested", "workspace": "Sales"}

    def candidates(self):
        return [1, 2]


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AGENT_OPS_AUTH", raising=False)
    app = type("App", (FakeApp,), {"calls": [], "usable": [FINANCE, FINANCE_TEST, SALES]})
    monkeypatch.setattr(wizard, "AgentOps", app)
    monkeypatch.setattr(wizard, "computer_time_zone", lambda: "America/New_York")
    monkeypatch.setattr(app_deploy, "node_problem", lambda: None)
    monkeypatch.setattr(app_deploy, "prepare", lambda log: app.calls.append("app packages"))
    monkeypatch.setattr(app_deploy, "signed_in_as", lambda: "me@example.com")
    monkeypatch.setattr(wizard.webbrowser, "open", lambda url: app.calls.append(("open", url)))
    return app


@pytest.fixture
def answer(monkeypatch):
    """Feed answers to the prompts; running out means it asked something unexpected."""
    def use(*answers):
        left = list(answers)
        monkeypatch.setattr(builtins, "input", lambda prompt="": left.pop(0))
        return left
    return use


def test_enter_all_the_way_installs_after_the_confirmation(fake, answer):
    # sign-in, right account, workspace, time zone, app, confirm, open
    left = answer("", "", "3", "", "", "y", "")
    assert wizard.run() == 0
    assert left == []
    assert fake.calls == [("sign in", "browser"), "activity", "all sign-ins", "app packages", ("use", "w1"),
                          ("init", "America/New_York", True), ("open", "https://example.com/app")]


def test_confirmation_needs_a_yes_and_no_changes_nothing(fake, answer, capsys):
    for reply in ("", "n"):
        fake.calls.clear()
        answer("", "", "3", "", "", reply)
        assert wizard.run() == 1
        assert fake.calls == [("sign in", "browser"), "activity"]
        assert "Nothing was created" in capsys.readouterr().out


def test_no_permission_stops_before_listing_workspaces(fake, answer, capsys):
    fake.denied = True
    answer("", "")
    assert wizard.run() == 1
    assert "turn on the setting" in capsys.readouterr().out


def test_wrong_account_signs_in_again(fake, answer):
    answer("", "n", "", "y", "3", "", "", "n")
    wizard.run()
    assert fake.calls[:3] == [("sign in", "browser"), "forget", ("sign in", "browser")]


def test_failed_sign_in_asks_again(fake, answer, capsys):
    fake.bad_methods = ("service-principal",)
    answer("3", "2", "", "3", "", "", "n")
    wizard.run()
    assert "no good" in capsys.readouterr().out
    assert fake.calls[0] == ("sign in", "azure-cli")


@pytest.mark.parametrize("typed, expected", [
    (["2"], "w3"), (["sales"], "w1"), (["Finance"], "w2"),  # an exact name wins over a longer one
    (["fin", "1"], "w2"),                                   # ambiguous: ask again
    (["9", "0", "nope", "", "test"], "w3"),                 # nonsense: ask again
])
def test_workspace_can_be_picked_by_number_or_name(fake, answer, typed, expected):
    left = answer(*typed)
    assert wizard.pick_workspace(fake(), None)["id"] == expected
    assert left == []


def test_enter_picks_the_workspace_used_before(fake, answer):
    answer("")
    assert wizard.pick_workspace(fake(), "w3") is FINANCE_TEST


def test_unusable_workspaces_are_shown_with_the_reason(fake, answer, capsys):
    fake.blocked = [({"id": "x", "displayName": "Old"}, "no Fabric capacity")]
    answer("1")
    wizard.pick_workspace(fake(), None)
    assert "no Fabric capacity: Old" in capsys.readouterr().out


def test_no_usable_workspace_explains_how_to_get_one(fake, answer, capsys):
    fake.usable = []
    answer("", "")
    assert wizard.run() == 1
    assert "Create a workspace" in capsys.readouterr().out


def test_missing_node_can_continue_with_the_report(fake, answer, monkeypatch):
    monkeypatch.setattr(app_deploy, "node_problem", lambda: "Node.js 22 is not installed.")
    answer("")  # Enter stops, so Node can be installed first
    assert wizard.run() == 1 and fake.calls == []
    answer("y", "", "", "3", "", "y", "n")
    assert wizard.run() == 0
    assert ("init", "America/New_York", False) in fake.calls and "app packages" not in fake.calls


def test_app_tool_on_another_account_is_signed_in_again(fake, answer, monkeypatch):
    accounts = iter(["other@example.com", "me@example.com"])
    monkeypatch.setattr(app_deploy, "signed_in_as", lambda: next(accounts))
    monkeypatch.setattr(app_deploy, "sign_in", lambda: fake.calls.append("app sign-in"))
    answer("", "", "3", "", "", "y", "", "n")
    assert wizard.run() == 0
    assert "app sign-in" in fake.calls


def test_app_tool_that_names_no_account_is_left_alone(fake, answer, monkeypatch):
    monkeypatch.setattr(app_deploy, "signed_in_as", lambda: app_deploy.UNNAMED)
    answer("", "", "3", "", "", "y", "n")
    assert wizard.run() == 0


def test_app_sign_in_failure_offers_the_report(fake, answer, monkeypatch):
    def fail(log):
        raise app_deploy.AppSkipped("npm broke")
    monkeypatch.setattr(app_deploy, "prepare", fail)
    answer("", "", "3", "", "", "y", "y", "n")
    assert wizard.run() == 0
    assert ("init", "America/New_York", False) in fake.calls


def test_existing_install_keeps_its_time_zone(fake, answer, capsys):
    fake.installed, fake.zone = True, "Europe/London"
    answer("", "", "3", "", "", "y", "n")
    wizard.run()
    assert ("init", "Europe/London", True) in fake.calls
    assert "already" in capsys.readouterr().out


@pytest.mark.parametrize("typed, zone", [
    ("america/new_york", "America/New_York"), ("new york", "America/New_York"), ("utc", "UTC"), ("London", "Europe/London")])
def test_time_zone_is_matched_loosely(typed, zone):
    assert wizard.find_time_zone(typed) == [zone]


def test_unknown_time_zone_asks_again(fake, answer):
    answer("Narnia", "Paris")
    assert wizard.pick_time_zone("UTC") == "Europe/Paris"


def test_setup_refuses_without_a_terminal(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli.main(["setup"]) == 1
    assert "agent-ops init --workspace" in capsys.readouterr().err


def test_ctrl_c_is_not_a_crash(monkeypatch, capsys):
    def stop(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr(wizard, "run", stop)
    assert cli.main(["setup"]) == 130
    assert "agent-ops setup" in capsys.readouterr().err
