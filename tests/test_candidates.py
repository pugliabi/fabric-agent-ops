from datetime import date, timedelta

import pytest

from agent_ops.candidates import build_candidates, propose_merges, rhythm, suggest
from agent_ops.core.identity import AliasResolver
from agent_ops.core.transform import Context, silver_row
from conftest import APP_ID, OBJECT_ID, USER

D = [date(2026, 12, 1) + timedelta(days=n) for n in range(10)]
P, Q = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"


def row(day, hour, activity="RunArtifact", action="Ran", key=P, **kw):
    return {"principal_key": key, "alias_key": key, "identity_type": "Service principal", "client_family": "Unknown client",
            "owner_upn": None, "event_date": day, "event_hour": hour, "activity": activity, "action": action,
            "surface": "Notebook", "workspace_id": "w1", "workspace_name": "W", "via_mcp": False,
            "creation_time_utc": f"{day}T{hour:02}:00:00", **kw}


class TestRhythm:
    def test_daily_schedule_scores_one(self):
        assert rhythm([(d, 6) for d in D]) == (1.0, {6})

    def test_single_day_is_not_a_rhythm(self):
        assert rhythm([(D[0], 6)] * 50) == (0.0, set())

    def test_burst_outside_the_slot_lowers_the_score(self):
        score, slots = rhythm([(d, 6) for d in D] + [(D[3], 14)] * 10)
        assert (score, slots) == (0.5, {6})

    def test_slot_on_fewer_than_half_the_days_does_not_repeat(self):
        assert rhythm([(d, 6) for d in D] + [(d, 9) for d in D[:4]])[1] == {6}

    def test_no_events(self):
        assert rhythm([]) == (0.0, set())


def label(rows, **kw):
    return build_candidates(rows, today=D[-1], **kw)[0]["suggested_label"]


class TestSuggestedLabel:
    schedule = [row(d, 6) for d in D]
    burst = [row(D[3], 14, "UpdateArtifact", "Built")] * 3

    def test_entra_agent_identity(self):
        graph = [{"object_id": P, "app_id": None, "display_name": "x", "is_agent_identity": True}]
        assert label(self.schedule, graph=graph) == "Agent"

    def test_loader_is_automation(self):
        assert label([row(D[0], 6, identity_type="Agent Ops loader")]) == "Automation"

    def test_power_automate_is_automation(self):
        rows = [row(D[0], 3, identity_type="User + client", client_family="Power Automate flow", owner_upn=USER)]
        assert label(rows) == "Automation"

    def test_scheduled_without_builds_is_automation(self):
        assert label(self.schedule) == "Automation"

    def test_bursty_builds_alone_are_an_agent(self):
        assert label(self.burst) == "Agent"

    def test_bursty_definition_read_is_an_agent(self):
        assert label([row(D[3], 14, "ItemDefinitionExported", "Looked")]) == "Agent"

    def test_schedule_plus_bursty_builds_is_mixed(self):
        assert label(self.schedule + self.burst) == "Mixed"

    def test_bursty_runs_only_are_unsure(self):
        assert label([row(D[0], 6)]) == "Unsure"

    def test_reason_is_always_given(self):
        assert build_candidates(self.schedule, today=D[-1])[0]["suggested_reason"]


def test_evidence_window_is_thirty_days():
    old = [row(D[0] - timedelta(days=60), 6)]
    c = build_candidates(old + [row(D[-1], 6)], today=D[-1])[0]
    assert c["events_30d"] == 1
    assert c["first_seen"].startswith("2026-10-02")


def test_merge_proposed_for_guids_active_together():
    rows = [row(d, 6) for d in D] + [row(d, 6, key=Q) for d in D]
    assert propose_merges(rows) == {P: [Q], Q: [P]}


def test_no_merge_proposed_for_one_shared_hour_or_other_workspaces():
    rows = [row(d, 6) for d in D[:3]] + [row(D[0], 6, key=Q)] + [row(d, 6, key=Q, workspace_id="w2") for d in D[1:3]]
    assert propose_merges(rows) == {}


def test_fixture_candidates(events, ua_map, classifier, graph):
    ctx = Context(AliasResolver(graph), ua_map, classifier, "UTC")
    rows = [r for e in events if (r := silver_row(e, ctx))]
    found = {c["principal_key"]: c for c in build_candidates(rows, today=date(2026, 12, 16), graph=graph)}
    assert set(found) == {OBJECT_ID, f"{USER}|Power Automate flow"}
    assert set(found[OBJECT_ID]["aliases"]) == {APP_ID, OBJECT_ID}
    assert found[OBJECT_ID]["display_name"] == "Example SP"
    assert found[f"{USER}|Power Automate flow"]["suggested_label"] == "Automation"


def test_evidence_uses_the_listed_workspace_name():
    c = build_candidates([row(D[0], 6, workspace_name=None)], today=D[-1], workspace_names={"w1": "Sales"})[0]
    assert c["workspaces"] == ["Sales"]


def test_background_jobs_are_named_after_the_person():
    graph = [{"object_id": P, "app_id": None, "display_name": USER, "is_agent_identity": False, "is_user": True}]
    c = build_candidates([row(D[0], 6, identity_type="User background jobs", owner_upn=USER)], today=D[-1], graph=graph)[0]
    assert (c["display_name"], c["owner_upn"]) == (f"{USER} (background jobs)", USER)
