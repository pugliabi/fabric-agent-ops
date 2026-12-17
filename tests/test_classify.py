import pytest


def test_every_fixture_activity_maps_to_a_known_action(events, classifier):
    unmapped = {e["Activity"] for e in events if classifier.action(e["Activity"]) == "Other"}
    assert unmapped == set()


@pytest.mark.parametrize("activity,action", [
    ("ItemDefinitionExported", "Looked"), ("UpdateArtifact", "Built"), ("RunArtifact", "Ran"),
    ("CreateFile", "Wrote data"), ("CreateArtifact", "Built"), ("ExportReport", "Looked"),
    ("StartRunNotebook", "Excluded"), ("StartSomethingNew", "Ran"), ("TakeOverDataset", "Other"), (None, "Other"),
])
def test_action(classifier, activity, action):
    assert classifier.action(activity) == action


@pytest.mark.parametrize("event,surface", [
    ({"ObjectType": "SynapseNotebook"}, "Notebook"),
    ({"ObjectType": "", "ArtifactKind": "Model"}, "Semantic model"),
    ({"ItemType": "SQLDatabase"}, "SQL database"),
    ({"ObjectType": "dataset"}, "Semantic model"),
    ({"ObjectType": "Eventhouse"}, "Other: Eventhouse"),
    ({"Activity": "GetGoal"}, "Scorecard"),
    ({"Activity": "ExportActivityEvents"}, "Tenant admin"),
    ({"Activity": "GetArtifactsViaAdminApi", "ObjectType": ""}, "Tenant admin"),
    ({"Activity": "CreateFolder"}, "Workspace"),
    ({"Activity": "GetSomethingNew"}, "Unknown"),
    ({"Activity": "RefreshDataset"}, "Semantic model"),
    ({"Activity": "CreateFile", "ObjectType": "Warehouse"}, "Lakehouse"),
])
def test_surface(classifier, event, surface):
    assert classifier.surface(event) == surface


def test_excluded_events_are_dropped(classifier):
    assert classifier.classify({"Activity": "StartRunNotebook", "ObjectType": "SynapseNotebook"}) is None


def test_mcp_operations_are_flagged(classifier):
    assert classifier.classify({"Activity": "ReadByPowerBIMCP"}).via_mcp is True
    assert classifier.classify({"Activity": "ViewReport"}).via_mcp is False
