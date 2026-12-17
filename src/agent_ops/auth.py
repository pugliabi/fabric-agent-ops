"""Tokens for the CLI. Browser sign-in by default, service principal from the environment."""

import base64
import json
import os

POWER_BI = "https://analysis.windows.net/powerbi/api/.default"
STORAGE = "https://storage.azure.com/.default"
SQL = "https://database.windows.net/.default"
GRAPH = "https://graph.microsoft.com/.default"

_VARS = ("AGENT_OPS_TENANT_ID", "AGENT_OPS_CLIENT_ID", "AGENT_OPS_CLIENT_SECRET")


class Auth:
    def __init__(self, method=None):
        """method is browser, service-principal or azure-cli. By default the environment decides."""
        from azure import identity as az

        method = method or os.environ.get("AGENT_OPS_AUTH")
        if not method:
            method = "service-principal" if all(os.environ.get(v) for v in _VARS) else "browser"
        self.method = method
        if method == "service-principal":
            missing = [v for v in _VARS if not os.environ.get(v)]
            if missing:
                raise SystemExit(f"Service principal sign-in needs {', '.join(missing)}")
            self._credential = az.ClientSecretCredential(*(os.environ[v] for v in _VARS))
        elif method == "azure-cli":
            self._credential = az.AzureCliCredential(process_timeout=60)
        else:
            self._credential = az.InteractiveBrowserCredential(
                tenant_id=os.environ.get("AGENT_OPS_TENANT_ID"),
                cache_persistence_options=az.TokenCachePersistenceOptions(name="agent-ops"))
        self._tokens = {}

    def token(self, scope):
        import time

        cached = self._tokens.get(scope)
        if not cached or cached.expires_on - time.time() < 300:
            cached = self._tokens[scope] = self._credential.get_token(scope)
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
