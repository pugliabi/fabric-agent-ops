from datetime import date, timedelta

import pytest

from agent_ops.core import transform as t
from agent_ops.core.identity import AliasResolver
from conftest import OBJECT_ID, USER


@pytest.fixture
def ctx(ua_map, classifier, graph):
    return t.Context(AliasResolver(graph), ua_map, classifier, "UTC")


@pytest.fixture
def silver(events, ctx):
    return [r for e in events if (r := t.silver_row(e, ctx))]


def test_silver_has_no_client_ip_and_no_people(events, ctx):
    rows = [r for e in events if (r := t.silver_row({**e, "ClientIP": "203.0.113.9"}, ctx))]
    assert "203.0.113.9" not in str(rows)
    assert USER not in {r["principal_key"] for r in rows}


def test_event_date_uses_the_configured_time_zone(ctx, graph):
    e = {"Id": "1", "UserId": OBJECT_ID, "Activity": "RunArtifact", "CreationTime": "2026-12-15T02:30:00"}
    row = t.silver_row(e, ctx._replace(tz="America/New_York"))
    assert (row["event_date"], row["event_hour"]) == (date(2026, 12, 14), 21)


def test_fact_total_equals_silver_rows(silver):
    fact = t.fact_rows(silver)
    assert sum(r["event_count"] for r in fact) == len(silver) > 0
    grain = ("event_date", "principal_key", "workspace_id", "item_key", "surface", "action")
    assert len({tuple(r[c] for c in grain) for r in fact}) == len(fact)


def test_every_fact_key_exists_in_its_dimension(silver):
    fact = t.fact_rows(silver)
    assert {r["workspace_id"] for r in fact} <= {r["workspace_id"] for r in t.dim_workspace_rows(silver, [])}
    assert {r["item_key"] for r in fact} <= {r["item_key"] for r in t.dim_item_rows(silver, [])}


def test_item_list_supplies_names_missing_from_lakehouse_events(silver):
    lake = next(r for r in silver if r["activity"] == "CreateFile")
    assert lake["item_name"] is None
    items = [{"workspace_id": lake["workspace_id"], "workspace_name": "Sales", "item_id": lake["item_key"],
              "item_name": "Sales_LH", "item_type": "Lakehouse"}]
    names = {r["item_key"]: r["item_name"] for r in t.dim_item_rows(silver, items)}
    spaces = {r["workspace_id"]: r["workspace_name"] for r in t.dim_workspace_rows(silver, items)}
    assert names[lake["item_key"]] == "Sales_LH"
    assert spaces[lake["workspace_id"]] == "Sales"


def test_dim_principal_joins_the_registry():
    cand = {"principal_key": "k", "display_name": "n", "suggested_label": "Agent", "owner_upn": None}
    reg = {"k": {"label": "Agent", "agent_name": "Bot", "owner_upn": "a@b.c", "tool": "x", "mixed": True}}
    row = t.dim_principal_rows([cand], reg)[0]
    assert (row["display_name"], row["owner_upn"], row["is_verified_agent"], row["mixed"]) == ("Bot", "a@b.c", True, True)


def test_unreviewed_principal_is_not_an_agent():
    cand = {"principal_key": "k", "display_name": "n", "suggested_label": "Agent", "owner_upn": "o@b.c"}
    row = t.dim_principal_rows([cand], {})[0]
    assert (row["label"], row["is_verified_agent"], row["owner_upn"]) == (None, False, "o@b.c")


LOG = [{"event_date": "2026-12-14", "loaded_through_utc": "2026-12-15T00:00:00"},
       {"event_date": "2026-12-15", "loaded_through_utc": "2026-12-16T00:00:00"},
       {"event_date": "2026-12-16", "loaded_through_utc": "2026-12-16T11:00:00"}]


def test_partial_day_is_not_loaded():
    dates = {r["date"]: r["is_loaded"] for r in t.dim_date_rows([], LOG, "UTC")}
    assert dates == {date(2026, 12, 14): True, date(2026, 12, 15): True, date(2026, 12, 16): False}


def test_local_day_needs_both_utc_days():
    dates = {r["date"]: r["is_loaded"] for r in t.dim_date_rows([], LOG, "America/New_York")}
    # 14 December in New York ends 05:00 UTC on the 15th; the 13th began on a UTC day that was never loaded.
    assert dates == {date(2026, 12, 13): False, date(2026, 12, 14): True, date(2026, 12, 15): True,
                     date(2026, 12, 16): False}


def test_unmapped_lists_other_activities_and_surfaces(ctx):
    base = {"Id": "1", "UserId": OBJECT_ID, "CreationTime": "2026-12-15T02:30:00"}
    rows = [t.silver_row({**base, "Activity": "TakeOverDataset", "ObjectType": "Report"}, ctx),
            t.silver_row({**base, "Activity": "ReadArtifact", "ObjectType": "Eventhouse"}, ctx)]
    assert {(r["kind"], r["value"], r["event_count"]) for r in t.unmapped_rows(rows)} == {
        ("Activity", "TakeOverDataset", 1), ("Object type", "Eventhouse", 1)}


class TestPlanRegistry:
    def cand(self, key, **kw):
        return {"principal_key": key, "identity_type": "Service principal", "suggested_label": "Agent", **kw}

    def test_label_follows_a_principal_whose_key_changed(self, graph):
        """Verified by app ID, then Graph consent arrives and the key becomes the object ID."""
        from conftest import APP_ID
        old = {APP_ID: {"label": "Agent", "agent_name": "Bot"}, OBJECT_ID: {"label": None}}
        new, moves, _ = t.plan_registry(old, [self.cand(OBJECT_ID)], AliasResolver(graph))
        assert new[OBJECT_ID]["agent_name"] == "Bot"
        assert moves == [(APP_ID, OBJECT_ID)]

    def test_a_label_on_the_target_is_never_overwritten(self, graph):
        from conftest import APP_ID
        old = {APP_ID: {"label": "Automation"}, OBJECT_ID: {"label": "Agent"}}
        new, moves, _ = t.plan_registry(old, [self.cand(OBJECT_ID)], AliasResolver(graph))
        assert (new[OBJECT_ID]["label"], moves) == ("Agent", [])

    def test_unlabelled_rows_that_disappeared_are_removed(self):
        old = {"gone": {"label": None}, "kept": {"label": "Ignore"}}
        new, _, stale = t.plan_registry(old, [], AliasResolver())
        assert stale == ["gone"] and "kept" in new

    def test_loader_is_registered_as_automation(self):
        c = self.cand("k|Agent Ops loader", identity_type="Agent Ops loader")
        new, _, _ = t.plan_registry({}, [c], AliasResolver())
        assert (new[c["principal_key"]]["label"], new[c["principal_key"]]["agent_name"]) == ("Automation", "Agent Ops loader")

    def test_a_person_can_relabel_the_loader(self):
        c = self.cand("k|Agent Ops loader", identity_type="Agent Ops loader")
        new, _, _ = t.plan_registry({c["principal_key"]: {"label": "Ignore"}}, [c], AliasResolver())
        assert new[c["principal_key"]]["label"] == "Ignore"


def test_last_thirty_days_ends_on_the_last_loaded_day():
    days = [date(2026, 11, 1) + timedelta(days=n) for n in range(40)]
    log = [{"event_date": str(d), "loaded_through_utc": f"{d + timedelta(days=1)}T00:00:00"} for d in days]
    log.append({"event_date": str(days[-1] + timedelta(days=1)), "loaded_through_utc": f"{days[-1] + timedelta(days=1)}T08:00:00"})
    window = [r["date"] for r in t.dim_date_rows([], log, "UTC") if r["is_last_30_days"]]
    assert (len(window), window[0], window[-1]) == (30, days[-30], days[-1])


def test_all_zero_workspace_is_no_workspace(ctx):
    e = {"Id": "1", "UserId": OBJECT_ID, "Activity": "RunArtifact", "CreationTime": "2026-12-15T02:30:00",
         "WorkspaceId": "00000000-0000-0000-0000-000000000000"}
    assert t.silver_row(e, ctx)["workspace_id"] == t.NONE_KEY


def test_activity_outside_a_workspace_is_never_shown_under_a_workspace_name(silver):
    stray = {**silver[0], "workspace_id": t.NONE_KEY, "workspace_name": "Sales"}
    names = {r["workspace_id"]: r["workspace_name"] for r in t.dim_workspace_rows([stray], [])}
    assert names[t.NONE_KEY] == "(no workspace)"
