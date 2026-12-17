import json

import pytest

from agent_ops.core.activity import ActivityApiError, HistoryEnd, NotPermitted, fetch_day


class Api:
    """Replays canned (status, headers, body) responses and records what was asked."""

    def __init__(self, *responses):
        self.responses, self.urls, self.slept = list(responses), [], []

    def get(self, url, headers):
        self.urls.append(url)
        status, hdrs, body = self.responses.pop(0)
        return status, hdrs, json.dumps(body)

    def fetch(self):
        return fetch_day("2026-12-15", lambda: "token", get=self.get, sleep=self.slept.append)


def page(ids, nxt=None):
    return 200, {}, {"activityEventEntities": [{"Id": i} for i in ids], "continuationUri": nxt}


def test_follows_continuation_past_empty_pages():
    api = Api(page(["a"], "https://next/1"), page([], "https://next/2"), page(["b"]))
    assert [e["Id"] for e in api.fetch()] == ["a", "b"]
    assert "startDateTime='2026-12-15T00:00:00.000Z'" in api.urls[0]
    assert api.urls[1:] == ["https://next/1", "https://next/2"]


def test_empty_day_is_not_an_error():
    assert Api(page([])).fetch() == []


def test_retry_after_is_honoured():
    api = Api((429, {"Retry-After": "7"}, {}), (503, {}, {}), page(["a"]))
    assert len(api.fetch()) == 1
    assert api.slept[0] == 7


def test_gives_up_after_five_attempts():
    api = Api(*[(500, {}, {})] * 6)
    with pytest.raises(ActivityApiError):
        api.fetch()
    assert len(api.urls) == 5


@pytest.mark.parametrize("status", [401, 403])
def test_permission_error_names_the_tenant_setting(status):
    with pytest.raises(NotPermitted, match="read-only admin APIs"):
        Api((status, {}, {})).fetch()


def test_bad_request_on_first_page_means_history_ended():
    with pytest.raises(HistoryEnd):
        Api((400, {}, {})).fetch()
