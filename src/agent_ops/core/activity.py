"""Client for the Fabric admin activity log. Standard library only: embedded in Load_AgentOps_NB."""

import json
import time
import urllib.error
import urllib.request

URL = "https://api.powerbi.com/v1.0/myorg/admin/activityevents"
ATTEMPTS = 5

PERMISSION_HELP = (
    "This identity cannot read the Fabric activity log. It must be a Fabric administrator, or a service "
    "principal in a security group allowed by the tenant setting \"Service principals can access read-only "
    "admin APIs\" (Fabric admin portal > Tenant settings > Admin API settings)."
)


class ActivityApiError(Exception):
    pass


class NotPermitted(ActivityApiError):
    pass


class HistoryEnd(ActivityApiError):
    """The day is older than the API keeps."""


def _get(url, headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError) as e:
        return 503, {}, str(e)


def _get_with_retry(url, token, get, sleep):
    for attempt in range(1, ATTEMPTS + 1):
        status, headers, body = get(url, {"Authorization": f"Bearer {token()}"})
        if status != 429 and status < 500:
            return status, body
        if attempt < ATTEMPTS:
            sleep(int(headers.get("Retry-After") or 2 ** attempt))
    raise ActivityApiError(f"The activity API still returned {status} after {ATTEMPTS} attempts: {body[:300]}")


def fetch_day(day, token, get=_get, sleep=time.sleep):
    """Every event of one UTC day (YYYY-MM-DD). token is a function that returns a bearer token."""
    url = f"{URL}?startDateTime='{day}T00:00:00.000Z'&endDateTime='{day}T23:59:59.999Z'"
    first, events = True, []
    while url:
        status, body = _get_with_retry(url, token, get, sleep)
        if status in (401, 403):
            raise NotPermitted(PERMISSION_HELP)
        if status == 400 and first:
            raise HistoryEnd(f"The activity API refused {day}: {body[:300]}")
        if status != 200:
            raise ActivityApiError(f"The activity API returned {status} for {day}: {body[:300]}")
        page = json.loads(body)
        events += page.get("activityEventEntities") or []
        url, first = page.get("continuationUri"), False
    return events
