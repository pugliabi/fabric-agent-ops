"""Fabric and Power BI REST calls, with retry, paging and long-running operations."""

import base64
import time

import requests

from .auth import POWER_BI, STORAGE

FABRIC = "https://api.fabric.microsoft.com/v1"
PBI = "https://api.powerbi.com/v1.0/myorg"
ONELAKE = "https://onelake.dfs.fabric.microsoft.com"


class FabricError(Exception):
    def __init__(self, status, code, message):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code = status, code


def definition(parts, fmt=None):
    body = {"parts": [{"path": path, "payloadType": "InlineBase64",
                       "payload": base64.b64encode(text.encode("utf-8")).decode()} for path, text in parts.items()]}
    return {**({"format": fmt} if fmt else {}), **body}


class FabricClient:
    def __init__(self, auth, log=lambda message: None):
        self.auth, self.log, self._http = auth, log, requests.Session()

    def request(self, method, url, scope=POWER_BI, attempts=6, **kw):
        if not url.startswith("https://"):
            url = FABRIC + url
        headers = kw.pop("headers", {})
        for attempt in range(attempts):
            r = self._http.request(method, url, timeout=120, **kw,
                                   headers={"Authorization": f"Bearer {self.auth.token(scope)}", **headers})
            if r.status_code not in (429, 502, 503, 504) or attempt == attempts - 1:
                break
            time.sleep(int(r.headers.get("Retry-After") or 2 ** attempt))
        if r.ok:
            return r
        try:
            body = r.json()
            error = body.get("error") if isinstance(body.get("error"), dict) else body
            details = "; ".join(str(d.get("message")) for d in error.get("moreDetails") or [])
            code = error.get("errorCode") or error.get("code")
            message = " ".join(filter(None, [error.get("message"), details])) or r.text[:500]
        except ValueError:
            code, message = None, r.text[:500]
        raise FabricError(r.status_code, code or "HttpError", message)

    def get(self, url, **kw):
        return self.request("GET", url, **kw).json()

    def list(self, url):
        page, items = self.get(url), []
        while True:
            items += page.get("value", [])
            if not page.get("continuationUri"):
                return items
            page = self.get(page["continuationUri"])

    def operation(self, method, url, body=None, timeout=900):
        """Run a call that may answer 202, and return the final JSON result (or {})."""
        r = self.request(method, url, json=body)
        if r.status_code != 202:
            return r.json() if r.content else {}
        location, deadline = r.headers["Location"], time.time() + timeout
        while time.time() < deadline:
            time.sleep(min(int(r.headers.get("Retry-After") or 2), 5))
            r = self.request("GET", location)
            state = r.json() if r.content else {}
            if state.get("status") == "Failed":
                error = state.get("error") or {}
                details = "; ".join(str(d.get("message")) for d in error.get("moreDetails") or [])
                raise FabricError(500, error.get("errorCode"), f"{error.get('message')} {details}".strip())
            if state.get("status") == "Succeeded":
                try:
                    return self.request("GET", location.split("?")[0].rstrip("/") + "/result").json()
                except FabricError as e:
                    if e.code in ("OperationHasNoResult", "OperationResultNotFound") or e.status in (400, 404):
                        return {}
                    raise
        raise FabricError(504, "Timeout", f"{method} {url} did not finish in {timeout} seconds")

    def run_job(self, workspace_id, item_id, job_type, parameters=None, timeout=3600):
        """Start an item job and wait for it. Returns the job instance."""
        body = {"executionData": {"parameters": parameters}} if parameters else None
        r = self.request("POST", f"/workspaces/{workspace_id}/items/{item_id}/jobs/instances?jobType={job_type}",
                         json=body)
        location, deadline = r.headers["Location"], time.time() + timeout
        while time.time() < deadline:
            time.sleep(10)
            try:
                job = self.get(location)
            except FabricError as e:
                if e.status == 404:  # the instance can take a moment to appear
                    continue
                raise
            if job["status"] in ("Completed", "Failed", "Cancelled", "Deduped"):
                return job
        raise FabricError(504, "Timeout", f"The {job_type} job did not finish in {timeout} seconds")

    def dax(self, workspace_id, model_id, query):
        body = {"queries": [{"query": query}], "serializerSettings": {"includeNulls": True}}
        r = self.request("POST", f"{PBI}/groups/{workspace_id}/datasets/{model_id}/executeQueries", json=body).json()
        return r["results"][0]["tables"][0]["rows"]

    def upload(self, workspace_id, lakehouse_id, path, text):
        """Write a small text file to the lakehouse Files area."""
        url, data = f"{ONELAKE}/{workspace_id}/{lakehouse_id}/Files/{path}", text.encode("utf-8")
        self.request("PUT", url + "?resource=file", scope=STORAGE)
        self.request("PATCH", url + "?action=append&position=0", scope=STORAGE, data=data)
        self.request("PATCH", url + f"?action=flush&position={len(data)}", scope=STORAGE)
