import azure.identity
import pytest
from azure.core.exceptions import ClientAuthenticationError

from agent_ops import app as app_module
from agent_ops import auth, installer


class Token:
    token, expires_on = "t", 9e12


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in (*auth._VARS, "AGENT_OPS_AUTH"):
        monkeypatch.delenv(name, raising=False)


class Browser:
    """Stands in for the real credential, which opens a browser unless it is given a record."""
    prompts = 0

    def __init__(self, authentication_record=None, **kw):
        self.record = authentication_record

    def authenticate(self, scopes):
        Browser.prompts += 1
        return azure.identity.AuthenticationRecord("tenant", "client", "login.microsoftonline.com", "home", "me@example.com")

    def get_token(self, scope):
        return Token


def test_browser_sign_in_is_remembered_by_the_next_command(monkeypatch):
    monkeypatch.setattr(azure.identity, "InteractiveBrowserCredential", Browser)
    Browser.prompts = 0
    auth.Auth().token("a")
    later = auth.Auth()
    later.token("b")
    assert Browser.prompts == 1 and later._credential.record.username == "me@example.com"
    auth.forget_account()
    auth.Auth().token("a")
    assert Browser.prompts == 2


def test_choice_order_is_flag_then_environment_then_saved(monkeypatch):
    assert auth.Auth(saved="azure-cli").method == "azure-cli"
    assert auth.Auth().method == "browser"
    monkeypatch.setenv("AGENT_OPS_AUTH", "azure-cli")
    assert auth.Auth(saved="browser").method == "azure-cli"
    assert auth.Auth("browser", saved="azure-cli").method == "browser"


def test_missing_service_principal_variables_are_named():
    with pytest.raises(auth.SignInError, match="AGENT_OPS_CLIENT_SECRET"):
        auth.Auth("service-principal")


def test_azure_failures_become_a_sign_in_error(monkeypatch):
    a = auth.Auth("azure-cli")

    def fail(scope):
        raise ClientAuthenticationError("Please run 'az login'")
    monkeypatch.setattr(a._credential, "get_token", fail)
    with pytest.raises(auth.SignInError, match="az login"):
        a.token("x")
    assert auth.SignInError in app_module.ERRORS


def test_command_line_uses_the_saved_method():
    installer.save_state({"auth": "azure-cli"})
    assert app_module.AgentOps().auth.method == "azure-cli"


def workspaces(monkeypatch, items, capacities):
    a = app_module.AgentOps(auth_method="azure-cli")
    monkeypatch.setattr(a.client, "list", lambda url: capacities if url == "/capacities" else items)
    return a.workspaces()


def test_only_workspaces_that_can_hold_fabric_items_are_offered(monkeypatch):
    def ws(name, capacity=None, kind="Workspace"):
        return {"id": name, "displayName": name, "type": kind, **({"capacityId": capacity} if capacity else {})}
    usable, blocked = workspaces(
        monkeypatch,
        [ws("zeta", "f"), ws("Alpha", "trial"), ws("pro"), ws("ppu", "pp"), ws("paused", "off"), ws("mine", "f", "Personal"),
         ws("hidden", "not-visible")],
        [{"id": "f", "sku": "F4", "state": "Active"}, {"id": "trial", "sku": "FT1", "state": "Active"},
         {"id": "pp", "sku": "PP3", "state": "Active"}, {"id": "off", "sku": "F2", "state": "Inactive"}])
    assert [w["displayName"] for w in usable] == ["Alpha", "hidden", "zeta"]
    assert {w["displayName"]: why for w, why in blocked} == {
        "pro": "no Fabric capacity", "ppu": "Premium Per User, which cannot hold Fabric items",
        "paused": "its capacity is paused"}
