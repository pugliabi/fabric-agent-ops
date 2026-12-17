"""Raw activity events to silver rows, dimensions and the daily fact.

Pure functions, standard library only: embedded in Transform_AgentOps_NB.
"""

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, NamedTuple, Optional
from zoneinfo import ZoneInfo

from .classify import OTHER
from .identity import EMPTY_GUID, LOADER, item_key, resolve_event

NONE_KEY = "(none)"


class Context(NamedTuple):
    resolver: Any
    ua_map: Any
    classifier: Any
    tz: str
    loader: Optional[dict] = None


def parse_utc(text):
    """Activity timestamps are UTC, with or without a zone suffix."""
    return datetime.fromisoformat(text.replace("Z", "")).replace(tzinfo=timezone.utc)


def silver_row(event, ctx):
    """One cleaned row, or None for people, system rows and excluded activities."""
    identity = resolve_event(event, ctx.resolver, ctx.ua_map, ctx.loader)
    if identity is None:
        return None
    what = ctx.classifier.classify(event)
    if what is None:
        return None
    workspace = event.get("WorkspaceId")
    local = parse_utc(event["CreationTime"]).astimezone(ZoneInfo(ctx.tz))
    return {
        "event_id": event["Id"],
        "creation_time_utc": event["CreationTime"],
        "event_date": local.date(),
        "event_hour": local.hour,
        "principal_key": identity.principal_key,
        "alias_key": identity.alias_key,
        "identity_type": identity.identity_type,
        "client_family": identity.family,
        "owner_upn": identity.owner,
        "user_type": event.get("UserType"),
        "activity": event.get("Activity"),
        "surface": what.surface,
        "action": what.action,
        "via_mcp": what.via_mcp,
        "workspace_id": workspace if workspace and workspace != EMPTY_GUID else NONE_KEY,
        "workspace_name": event.get("WorkSpaceName") or None,
        "item_key": item_key(event) or NONE_KEY,
        "item_name": next((event[k] for k in ("ItemName", "ArtifactName", "DatasetName", "ReportName",
                                              "ObjectDisplayName") if event.get(k)), None),
    }


FACT_GRAIN = ("event_date", "principal_key", "workspace_id", "item_key", "surface", "action")


def fact_rows(silver):
    counts = Counter(tuple(r[c] for c in FACT_GRAIN) for r in silver)
    return [{**dict(zip(FACT_GRAIN, key)), "event_count": n} for key, n in counts.items()]


def plan_registry(registry, candidates, resolver):
    """Return (registry after this run, [(old key, new key)] to move, [keys] to delete).

    A label moves with its principal when a merge or a Graph lookup gives that principal a
    new key. Otherwise a verified agent would silently drop out of the numbers.
    """
    new, moves = dict(registry), []
    for key in sorted(registry):
        suffix = key.partition("|")[2]
        target = key if suffix == LOADER else resolver.resolve(key)
        if target != key and registry[key].get("label") and not new.get(target, {}).get("label"):
            new[target] = new.pop(key)
            moves.append((key, target))
    current = {c["principal_key"] for c in candidates}
    stale = [k for k, r in new.items() if k not in current and not r.get("label")]
    for key in stale:
        del new[key]
    for c in candidates:
        row = new.setdefault(c["principal_key"], {"label": None})
        if c["identity_type"] == LOADER and not row.get("label"):
            new[c["principal_key"]] = {**row, "label": "Automation", "agent_name": LOADER}
    return new, moves, stale


def dim_principal_rows(candidates, registry):
    rows = []
    for c in candidates:
        reg = registry.get(c["principal_key"], {})
        rows.append({
            **c,
            "label": reg.get("label"),
            "agent_name": reg.get("agent_name"),
            "display_name": reg.get("agent_name") or c["display_name"],
            "owner_upn": reg.get("owner_upn") or c["owner_upn"],
            "tool": reg.get("tool"),
            "mixed": bool(reg.get("mixed")),
            "is_verified_agent": reg.get("label") == "Agent",
        })
    return rows


def dim_alias_rows(silver, graph, resolver):
    pairs = {r["alias_key"]: r["principal_key"] for r in silver if not r["principal_key"].endswith(f"|{LOADER}")}
    active = set(pairs.values())
    for p in graph:
        for alias in (p["object_id"], p.get("app_id")):
            if alias and resolver.resolve(alias.lower()) in active:
                pairs[alias.lower()] = resolver.resolve(alias.lower())
    return [{"alias_key": a, "principal_key": p} for a, p in sorted(pairs.items())]


def dim_workspace_rows(silver, items):
    names = {NONE_KEY: "(no workspace)"}
    for r in silver:
        if r["workspace_id"] == NONE_KEY:
            continue
        if r["workspace_name"] or r["workspace_id"] not in names:
            names[r["workspace_id"]] = r["workspace_name"]
    current = {i["workspace_id"]: i["workspace_name"] for i in items}
    return [{"workspace_id": k, "workspace_name": current.get(k) or v or f"Unresolved ({k})"} for k, v in names.items()]


def dim_item_rows(silver, items):
    names, surfaces = {NONE_KEY: "(no item)"}, {}
    for r in silver:
        key = r["item_key"]
        if key == NONE_KEY:
            continue
        if r["item_name"] or key not in names:
            names[key] = r["item_name"]
        surfaces.setdefault(key, Counter())[r["surface"]] += 1
    current = {i["item_id"]: i["item_name"] for i in items}
    return [{"item_key": k, "item_name": current.get(k) or v or f"Unresolved ({k})",
             "item_surface": surfaces[k].most_common(1)[0][0] if k in surfaces else "Unknown"}
            for k, v in names.items()]


def dim_date_rows(fact, load_log, tz):
    """Every day from first to last. is_loaded is true only when the whole local day was loaded."""
    zone = ZoneInfo(tz)
    through = {date.fromisoformat(str(r["event_date"])): parse_utc(str(r["loaded_through_utc"])) for r in load_log}

    def complete(day):
        start = datetime.combine(day, time(), zone).astimezone(timezone.utc)
        end = datetime.combine(day + timedelta(days=1), time(), zone).astimezone(timezone.utc)
        utc_day = start.date()
        while datetime.combine(utc_day, time(), timezone.utc) < end:
            needed = min(end, datetime.combine(utc_day + timedelta(days=1), time(), timezone.utc))
            if utc_day not in through or through[utc_day] < needed:
                return False
            utc_day += timedelta(days=1)
        return True

    days = {r["event_date"] for r in fact}
    for utc_day, until in through.items():
        days.add(datetime.combine(utc_day, time(), timezone.utc).astimezone(zone).date())
        days.add((until - timedelta(microseconds=1)).astimezone(zone).date())
    if not days:
        return []
    first, last = min(days), max(days)
    rows = []
    for n in range((last - first).days + 1):
        d = first + timedelta(days=n)
        rows.append({"date": d, "is_loaded": complete(d), "week_start": d - timedelta(days=d.weekday()),
                     "month_start": d.replace(day=1), "month_label": d.strftime("%b %Y"), "day_name": d.strftime("%a")})
    last_loaded = max((r["date"] for r in rows if r["is_loaded"]), default=None)
    for r in rows:
        r["is_last_30_days"] = last_loaded is not None and timedelta(0) <= last_loaded - r["date"] < timedelta(days=30)
    return rows


def unmapped_rows(silver):
    """Activity names and object types the maps do not cover yet."""
    counts = Counter()
    for r in silver:
        if r["action"] == OTHER:
            counts["Activity", r["activity"] or "(blank)"] += 1
        if r["surface"].startswith(f"{OTHER}: "):
            counts["Object type", r["surface"][len(OTHER) + 2:]] += 1
    return [{"kind": kind, "value": value, "event_count": n} for (kind, value), n in counts.most_common()]
