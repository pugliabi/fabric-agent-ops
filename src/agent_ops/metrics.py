"""Reads the numbers from AgentOps_SM, so every definition lives in the model only."""

HEADLINE = ("Daily Active Agents", "Weekly Active Agents", "Monthly Active Agents", "Active Principals",
            "Unreviewed Identities", "Active Automations", "Agents per Person", "Stickiness", "Agent Events",
            "Agent Active Days", "Agent Workspaces", "Agent Items", "Last Loaded Day")
# These follow the date filter, so the headline applies the same 30 days the monthly number uses.
FOLLOWS_DATES = {"Active Principals", "Unreviewed Identities", "Active Automations", "Agents per Person", "Agent Events",
                 "Agent Active Days", "Agent Workspaces", "Agent Items"}
SLICES = {"surface": "dim_surface[surface]", "action": "dim_action[action]", "workspace": "dim_workspace[workspace_name]",
          "agent": "dim_principal[display_name]", "item": "dim_item[item_name], dim_item[item_surface], dim_item[item_key]"}
TOP_ITEMS = 20
PERIODS = {"day": "dim_date[date]", "week": "dim_date[week_start]", "month": "dim_date[month_start]"}
LAST_30 = "dim_date[is_last_30_days] = TRUE ()"


def _clean(rows):
    """'table[column]' and '[Measure]' become plain names."""
    return [{key.partition("[")[2].rstrip("]"): value for key, value in row.items()} for row in rows]


def _check(names, allowed, what):
    for name in names:
        if name not in allowed:
            raise ValueError(f"Unknown {what} '{name}'. Choose from {', '.join(allowed)}.")


def read_metrics(query, by=(), period=(), agent=None):
    """query is a function that runs a DAX query and returns its rows. agent is a principal key."""
    _check(by, SLICES, "slice")
    _check(period, PERIODS, "period")
    cells = ", ".join(f'"{m}", ' + (f"CALCULATE ( [{m}], {LAST_30} )" if m in FOLLOWS_DATES else f"[{m}]")
                      for m in HEADLINE)
    only = ""
    if agent:
        quoted = agent.replace('"', '""')
        only = f'TREATAS ( {{ "{quoted}" }}, dim_principal[principal_key] )'
    also = f"{only}, " if only else ""
    headline = {k: 0 if v is None and k != "Last Loaded Day" else v
                for k, v in _clean(query(f"EVALUATE CALCULATETABLE ( ROW ( {cells} ), {only} )" if only else f"EVALUATE ROW ( {cells} )"))[0].items()}
    result = {"headline": headline, "slices": {}, "trend": {}}
    measures = '"Active Agents", [Active Agents], "Agent Events", [Agent Events]'
    for name in by:
        table = (f"SUMMARIZECOLUMNS ( {SLICES[name]}, TREATAS ( {{ TRUE () }}, dim_date[is_last_30_days] ), "
                 f"{also}{measures} )")
        if name == "item":
            table, order = f"TOPN ( {TOP_ITEMS}, {table}, [Agent Events], DESC )", "[Agent Events] DESC, dim_item[item_name]"
        else:
            order = f"[Active Agents] DESC, [Agent Events] DESC, {SLICES[name]}"
        result["slices"][name] = _clean(query(f"EVALUATE {table} ORDER BY {order}"))
    for name in period:
        result["trend"][name] = _clean(query(
            f"EVALUATE SUMMARIZECOLUMNS ( {PERIODS[name]}, {also}{measures} ) ORDER BY {PERIODS[name]}"))
    return result
