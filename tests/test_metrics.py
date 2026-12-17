import pytest

from agent_ops.metrics import HEADLINE, read_metrics


class FakeModel:
    """Answers DAX queries the way executeQueries does, and keeps them."""

    def __init__(self):
        self.queries = []

    def __call__(self, dax):
        self.queries.append(dax)
        if dax.startswith("EVALUATE ROW"):
            return [{f"[{name}]": 1 for name in HEADLINE}]
        return [{"dim_surface[surface]": "Report", "[Active Agents]": 2, "[Agent Events]": 9}]


def test_headline_uses_the_model_measures():
    out = read_metrics(FakeModel())
    assert out["headline"]["Monthly Active Agents"] == 1
    assert "slices" in out and out["slices"] == {} and out["trend"] == {}


def test_slices_cover_the_same_thirty_days_as_the_headline():
    model = FakeModel()
    out = read_metrics(model, by=["surface"])
    assert out["slices"]["surface"] == [{"surface": "Report", "Active Agents": 2, "Agent Events": 9}]
    assert "dim_date[is_last_30_days]" in model.queries[-1]


@pytest.mark.parametrize("period,column", [("day", "dim_date[date]"), ("week", "dim_date[week_start]"),
                                           ("month", "dim_date[month_start]")])
def test_trend_groups_by_the_requested_period(period, column):
    model = FakeModel()
    read_metrics(model, period=[period])
    assert column in model.queries[-1]


def test_unknown_slice_is_rejected():
    with pytest.raises(ValueError, match="colour"):
        read_metrics(FakeModel(), by=["colour"])


def test_blank_headline_counts_are_zero():
    assert read_metrics(lambda dax: [{f"[{n}]": None for n in HEADLINE}])["headline"]["Active Automations"] == 0


def test_one_agent_filters_the_headline_slices_and_trend():
    model = FakeModel()
    read_metrics(model, by=["surface"], period=["day"], agent='bot "x"')
    assert len(model.queries) == 3
    assert all('TREATAS ( { "bot ""x""" }, dim_principal[principal_key] )' in q for q in model.queries)


def test_without_an_agent_nothing_is_filtered_to_one():
    model = FakeModel()
    read_metrics(model, by=["item"], period=["day"])
    assert not any("dim_principal[principal_key]" in q for q in model.queries)


def test_trend_carries_usage_as_well_as_agents():
    model = FakeModel()
    read_metrics(model, period=["day"])
    assert "[Agent Events]" in model.queries[-1]


def test_item_slice_keeps_items_with_the_same_name_apart():
    model = FakeModel()
    read_metrics(model, by=["item"])
    assert "dim_item[item_key]" in model.queries[-1]
