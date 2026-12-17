"""Evidence and suggested labels. Rules only, no model calls.

Standard library only: embedded in Transform_AgentOps_NB.
"""

from collections import defaultdict
from datetime import timedelta
from math import ceil

from agent_ops.core.identity import BACKGROUND, LOADER

WINDOW_DAYS = 30
SCHEDULED = 0.8        # rule 4: at or above this, the identity is a schedule
SCHEDULED_BLOCK = 0.5  # rule 6: at or above this, part of the identity is a schedule
DEFINITION_READS = {"ItemDefinitionExported", "ReadByPowerBIMCP"}


def rhythm(slots):
    """Return (score, repeating hours) for a list of (date, hour).

    An hour repeats when it occurs on at least half of the active days, and on at least
    two: anything seen on a single day would otherwise look perfectly scheduled.
    """
    if not slots:
        return 0.0, set()
    days_by_hour = defaultdict(set)
    for day, hour in slots:
        days_by_hour[hour].add(day)
    needed = max(2, ceil(len({day for day, _ in slots}) / 2))
    repeating = {hour for hour, days in days_by_hour.items() if len(days) >= needed}
    return round(sum(hour in repeating for _, hour in slots) / len(slots), 3), repeating


def suggest(identity_type, families, rhythm_score, builds, bursty_changes):
    """Spec section 7, except that Mixed is tested before Agent, which would always match first."""
    if identity_type == "Entra agent identity":
        return "Agent", "Microsoft Entra classifies it as an agent identity"
    if identity_type == LOADER:
        return "Automation", "It runs AgentOps_Daily_PL"
    if identity_type == "User + client" and "Power Automate flow" in families:
        return "Automation", "Power Automate flows running under a person's account"
    percent = f"{rhythm_score:.0%}"
    if rhythm_score >= SCHEDULED and not builds:
        return "Automation", f"{percent} of events fall in hours that repeat, and it never builds anything"
    if bursty_changes and rhythm_score >= SCHEDULED_BLOCK:
        return "Mixed", (f"{percent} of events look scheduled, but {bursty_changes} definition reads or builds "
                         "fall outside those hours. Split it into two identities")
    if bursty_changes:
        return "Agent", f"{bursty_changes} definition reads or builds outside any repeating schedule"
    return "Unsure", f"{percent} of events look scheduled and nothing else stands out"


def propose_merges(rows):
    """Pairs of unnamed service principals active in the same workspaces in the same hours."""
    active = defaultdict(set)
    for r in rows:
        if r["identity_type"] == "Service principal":
            active[r["principal_key"]].add((r["workspace_id"], r["event_date"], r["event_hour"]))
    by_slot = defaultdict(set)
    for key, slots in active.items():
        for slot in slots:
            by_slot[slot].add(key)
    shared = defaultdict(int)
    for keys in by_slot.values():
        for a in keys:
            for b in keys:
                if a != b:
                    shared[a, b] += 1
    proposals = defaultdict(list)
    for (a, b), n in sorted(shared.items()):
        if n >= 2 and n / min(len(active[a]), len(active[b])) >= 0.5:
            proposals[a].append(b)
    return dict(proposals)


def build_candidates(silver, today, graph=(), workspace_names=None):
    """One dict per non-human identity, busiest first."""
    names, workspace_names = {p["object_id"].lower(): p for p in graph}, workspace_names or {}
    cutoff = today - timedelta(days=WINDOW_DAYS - 1)
    by_key = defaultdict(list)
    for r in silver:
        by_key[r["principal_key"]].append(r)
    # Graph already settled the aliases of the principals it knows.
    merges = propose_merges([r for r in silver if r["event_date"] >= cutoff and r["principal_key"] not in names])

    result = []
    for key, rows in by_key.items():
        recent = [r for r in rows if r["event_date"] >= cutoff]
        score, repeating = rhythm([(r["event_date"], r["event_hour"]) for r in recent])
        entra = names.get(key)
        types = {r["identity_type"] for r in rows}
        identity_type = "Service principal" if "Service principal" in types else min(types)
        if entra and entra.get("is_agent_identity"):
            identity_type = "Entra agent identity"
        families = sorted({r["client_family"] for r in rows})
        builds = sum(r["action"] == "Built" for r in recent)
        bursty = sum((r["action"] == "Built" or r["activity"] in DEFINITION_READS)
                     and r["event_hour"] not in repeating for r in recent)
        label, reason = suggest(identity_type, families, score, builds, bursty)
        base, _, suffix = key.partition("|")
        base_name = names[base]["display_name"] if base in names else base
        if identity_type == BACKGROUND:
            suffix = "background jobs"
        result.append({
            "principal_key": key,
            "identity_type": identity_type,
            "display_name": f"{base_name} ({suffix})" if suffix else base_name,
            "name_resolved": bool(entra) or "@" in base or base in names,
            "owner_upn": next((r["owner_upn"] for r in rows if r["owner_upn"]), None),
            "aliases": sorted({r["alias_key"] for r in rows}),
            "client_families": families,
            "events_30d": len(recent),
            "first_seen": min(r["creation_time_utc"] for r in rows),
            "last_seen": max(r["creation_time_utc"] for r in rows),
            "surfaces": sorted({r["surface"] for r in recent}),
            "actions": sorted({r["action"] for r in recent}),
            "workspaces": sorted({workspace_names.get(r["workspace_id"]) or r["workspace_name"] or r["workspace_id"] for r in recent}),
            "rhythm_score": score,
            "via_mcp": any(r["via_mcp"] for r in recent),
            "possible_merges": merges.get(key, []),
            "suggested_label": label,
            "suggested_reason": reason,
        })
    return sorted(result, key=lambda c: (-c["events_30d"], c["principal_key"]))
