import pytest

from agent_ops.registry import UnknownPrincipal, find_principal

ROWS = [{"principal_key": "aaaa-1", "evidence": {"aliases": ["aaaa-1", "bbbb-2"], "display_name": "My-Entra-App"}, "agent_name": "Bot"},
        {"principal_key": "p@x.y|Script or SDK", "evidence": {"aliases": ["p@x.y|Script or SDK"]}, "agent_name": None},
        {"principal_key": "aaaa-9", "evidence": None, "agent_name": None}]


@pytest.mark.parametrize("text,key", [
    ("aaaa-1", "aaaa-1"), ("AAAA-1", "aaaa-1"), ("bbbb-2", "aaaa-1"), ("bot", "aaaa-1"), ("my-entra-app", "aaaa-1"), ("bbbb", "aaaa-1"),
    ("p@x.y", "p@x.y|Script or SDK")])
def test_find_principal_by_key_alias_name_or_unique_prefix(text, key):
    assert find_principal(ROWS, text)["principal_key"] == key


@pytest.mark.parametrize("text,message", [("aaaa", "matches more than one"), ("zzz", "No identity")])
def test_ambiguous_or_missing_is_an_error(text, message):
    with pytest.raises(UnknownPrincipal, match=message):
        find_principal(ROWS, text)
