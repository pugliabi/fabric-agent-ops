"""Tokens for the CLI. Browser sign-in by default, service principal from the environment."""

import base64
import json
import os
from pathlib import Path

POWER_BI = "https://analysis.windows.net/powerbi/api/.default"
STORAGE = "https://storage.azure.com/.default"
SQL = "https://database.windows.net/.default"
GRAPH = "https://graph.microsoft.com/.default"

_VARS = ("AGENT_OPS_TENANT_ID", "AGENT_OPS_CLIENT_ID", "AGENT_OPS_CLIENT_SECRET")

# Which account signed in through the browser: names and IDs, no token. Tokens stay in the system's own credential store.
ACCOUNT = Path(".agent-ops/account.json")


class SignInError(Exception):
    pass


def default_method(saved=None):
    """The environment's choice, else what was used here before, else whatever the environment has credentials for."""
    return os.environ.get("AGENT_OPS_AUTH") or saved or (
        "service-principal" if all(os.environ.get(v) for v in _VARS) else "browser")


def forget_account():
    ACCOUNT.unlink(missing_ok=True)


class Auth:
    def __init__(self, method=None, saved=None):
        """method is browser, service-principal or azure-cli. saved is the one used for the last install."""
        from azure import identity as az

        self.method = method = method or default_method(saved)
        if method == "service-principal":
            missing = [v for v in _VARS if not os.environ.get(v)]
            if missing:
                raise SignInError(f"Service principal sign-in needs {', '.join(missing)}")
            self._credential = az.ClientSecretCredential(*(os.environ[v] for v in _VARS))
        elif method == "azure-cli":
            self._credential = az.AzureCliCredential(process_timeout=60)
        else:
            self._record = az.AuthenticationRecord.deserialize(ACCOUNT.read_text("utf-8")) if ACCOUNT.exists() else None
            self._credential = az.InteractiveBrowserCredential(
                authentication_record=self._record,
                tenant_id=os.environ.get("AGENT_OPS_TENANT_ID"),
                cache_persistence_options=az.TokenCachePersistenceOptions(name="agent-ops"))
        self._tokens = {}

    def token(self, scope):
        import time

        from azure.core.exceptions import ClientAuthenticationError

        cached = self._tokens.get(scope)
        if not cached or cached.expires_on - time.time() < 300:
            try:
                if self.method == "browser" and self._record is None:
                    self._record = self._credential.authenticate(scopes=[scope])
                    ACCOUNT.parent.mkdir(exist_ok=True)
                    ACCOUNT.write_text(self._record.serialize(), "utf-8")
                cached = self._tokens[scope] = self._credential.get_token(scope)
            except ClientAuthenticationError as e:
                raise SignInError(f"Could not sign in ({self.method}): {str(e).splitlines()[0]}") from e
        return cached.token

    def principal(self):
        """Who is signed in: {"kind", "name", "keys"}. keys are the forms the activity log uses, main one first."""
        payload = self.token(POWER_BI).split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        upn = claims.get("upn") or claims.get("unique_name")
        if upn:
            return {"kind": "user", "name": upn, "keys": [upn.lower(), claims["oid"].lower()]}
        return {"kind": "service principal", "name": claims["appid"],
                "keys": [claims["oid"].lower(), claims["appid"].lower()]}
