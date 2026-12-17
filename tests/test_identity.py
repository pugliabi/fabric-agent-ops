import pytest

from agent_ops.core.identity import AliasResolver, normalize_user_id, resolve_event
from conftest import APP_ID, OBJECT_ID, USER

G1, G2, G3 = ("11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222",
              "33333333-3333-3333-3333-333333333333")


@pytest.mark.parametrize("raw,expected", [
    (f"app:{G1}@{G2}", ("principal", G1)),
    (G1, ("principal", G1)),
    ("ABCDEF00-1111-1111-1111-111111111111", ("principal", "abcdef00-1111-1111-1111-111111111111")),
    ("Some.One@Example.com", ("user", "some.one@example.com")),
    ("System", ("system", None)),
    ("Unknown", ("system", None)),
    ("", ("system", None)),
    (None, ("system", None)),
    ("not-a-recognised-form", ("system", None)),
])
def test_normalize_user_id(raw, expected):
    assert normalize_user_id(raw) == expected


@pytest.mark.parametrize("ua,family", [
    ("azure-logic-apps/1.0 (workflow 0; version 0) microsoft-flow/1.0", "Power Automate flow"),
    ("Python-urllib/3.10", "Script or SDK"),
    ("node", "Script or SDK"),
    ("OneLakeClient/2026.145.0.0 APN/1.0 Azure Blob FS", "Spark or OneLake client"),
    ("Mozilla/5.0 (Windows NT 10.0)", "Interactive (human)"),
    ("Power%20BI/1.2 CFNetwork/3896", "Interactive (human)"),
    ("", "Unknown client"),
    (None, "Unknown client"),
    ("Unknown", "Unknown client"),
])
def test_user_agent_family(ua_map, ua, family):
    assert ua_map.family(ua) == family


def test_graph_maps_app_id_and_object_id_to_object_id(graph):
    r = AliasResolver(graph)
    assert r.resolve(APP_ID) == r.resolve(OBJECT_ID) == OBJECT_ID


def test_without_graph_each_guid_is_its_own_principal():
    assert AliasResolver().resolve(G1) == G1


def test_manual_split_wins_over_graph(graph):
    r = AliasResolver(graph, [{"alias_key": APP_ID, "principal_key": APP_ID, "action": "split"}])
    assert r.resolve(APP_ID) == APP_ID
    assert r.resolve(OBJECT_ID) == OBJECT_ID


def test_merging_a_principal_takes_its_graph_aliases_with_it(graph):
    r = AliasResolver(graph, [{"alias_key": OBJECT_ID, "principal_key": G1, "action": "merge"}])
    assert r.resolve(APP_ID) == G1


def test_circular_merges_terminate_on_one_key():
    r = AliasResolver([], [
        {"alias_key": G1, "principal_key": G2, "action": "merge"},
        {"alias_key": G2, "principal_key": G1, "action": "merge"},
    ])
    assert r.resolve(G1) == r.resolve(G2)


def test_fixture_yields_one_service_principal_and_one_flow_candidate(events, ua_map, graph):
    resolver = AliasResolver(graph)
    found = {i.principal_key: i for e in events if (i := resolve_event(e, resolver, ua_map))}
    assert set(found) == {OBJECT_ID, f"{USER}|Power Automate flow"}
    assert found[f"{USER}|Power Automate flow"].owner == USER


def test_system_and_unknown_rows_yield_no_identity(events, ua_map):
    rows = [e for e in events if e["UserId"] in ("System", "Unknown", "None", None)]
    assert len(rows) == 18
    assert all(resolve_event(e, AliasResolver(), ua_map) is None for e in rows)


def test_user_candidate_can_be_merged_into_a_service_principal(ua_map):
    r = AliasResolver([], [{"alias_key": f"{USER}|Script or SDK", "principal_key": G1, "action": "merge"}])
    ident = resolve_event({"UserId": USER, "UserAgent": "Python-urllib/3.10"}, r, ua_map)
    assert ident.principal_key == G1


class TestLoader:
    """Agent Ops' own runs are separated from whatever else the installing identity does."""

    loader = {"principals": {USER, G1}, "items": {G3}, "key": USER}

    def test_own_item_activity_becomes_the_loader(self, ua_map):
        i = resolve_event({"UserId": G1, "ObjectId": G3}, AliasResolver(), ua_map, self.loader)
        assert i.principal_key == f"{USER}|Agent Ops loader"  # every form of the installer is one loader

    def test_user_with_blank_client_on_own_item_becomes_the_loader(self, ua_map):
        i = resolve_event({"UserId": USER, "ObjectId": G3}, AliasResolver(), ua_map, self.loader)
        assert i.principal_key == f"{USER}|Agent Ops loader"

    def test_other_items_keep_the_normal_identity(self, ua_map):
        i = resolve_event({"UserId": G1, "ObjectId": G2}, AliasResolver(), ua_map, self.loader)
        assert i.principal_key == G1

    def test_person_in_a_browser_stays_human(self, ua_map):
        e = {"UserId": USER, "ObjectId": G3, "UserAgent": "Mozilla/5.0"}
        assert resolve_event(e, AliasResolver(), ua_map, self.loader) is None


def test_persons_object_id_is_their_background_jobs(ua_map):
    """Scheduled runs log a person's object ID, which looks exactly like a service principal."""
    graph = [{"object_id": G1, "app_id": None, "display_name": USER, "is_agent_identity": False, "is_user": True}]
    i = resolve_event({"UserId": G1}, AliasResolver(graph), ua_map)
    assert (i.principal_key, i.identity_type, i.owner) == (G1, "User background jobs", USER)


def test_an_all_zero_item_id_is_no_item():
    from agent_ops.core.identity import item_key
    zero = "00000000-0000-0000-0000-000000000000"
    assert not item_key({"ItemId": zero})
    assert item_key({"ItemId": zero, "DatasetId": "11111111-1111-1111-1111-111111111111"}).startswith("1111")
