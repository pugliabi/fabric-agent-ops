"""Who did it. Pure functions, standard library only: embedded in Transform_AgentOps_NB."""

import csv
import io
import re
from typing import NamedTuple, Optional

GUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_BARE = re.compile(rf"^{GUID}$")
_APP = re.compile(rf"^app:({GUID})@{GUID}$")

INTERACTIVE = "Interactive (human)"
UNKNOWN_CLIENT = "Unknown client"
LOADER = "Agent Ops loader"
BACKGROUND = "User background jobs"

ITEM_KEYS = ("ItemId", "ArtifactId", "DatasetId", "ReportId", "ObjectId")


class Identity(NamedTuple):
    principal_key: str
    alias_key: str
    identity_type: str
    owner: Optional[str]
    family: str


def normalize_user_id(user_id):
    """Return (kind, raw_key). Kind is principal, user or system; system has no key."""
    value = (user_id or "").strip().lower()
    if match := _APP.match(value):
        return "principal", match.group(1)
    if _BARE.match(value):
        return "principal", value
    if "@" in value and not value.startswith("app:"):
        return "user", value
    return "system", None


EMPTY_GUID = "00000000-0000-0000-0000-000000000000"  # the log's way of saying "none"


def item_key(event):
    """The most reliable item identifier on an event. ObjectId is sometimes a name."""
    return next((str(event[k]) for k in ITEM_KEYS if event.get(k) and event[k] != EMPTY_GUID), None)


class UserAgentMap:
    def __init__(self, rows):
        self._rows = [(re.compile(pattern, re.IGNORECASE), family) for pattern, family in rows]
        self._cache = {}

    @classmethod
    def from_csv(cls, text):
        return cls([(r["pattern"], r["family"]) for r in csv.DictReader(io.StringIO(text))])

    def family(self, user_agent):
        key = user_agent or ""
        if key not in self._cache:
            self._cache[key] = next((f for p, f in self._rows if p.search(key)), UNKNOWN_CLIENT)
        return self._cache[key]


class AliasResolver:
    """Collapses every alias of a principal into one key. Manual overrides always win."""

    def __init__(self, graph_principals=(), overrides=()):
        self._graph, self._people = {}, {}
        for p in graph_principals:
            target = p["object_id"].lower()
            self._graph[target] = target
            if p.get("is_user"):
                self._people[target] = p["display_name"]
            if p.get("app_id"):
                self._graph[p["app_id"].lower()] = target
        self._merge, self._split = {}, set()
        for o in overrides:
            alias = o["alias_key"]
            if o["action"] == "split":
                self._split.add(alias)
            else:
                self._merge[alias] = o["principal_key"]

    def person(self, key):
        """The UPN when this GUID is a person's object ID, which is how scheduled runs are logged."""
        return self._people.get(key)

    def resolve(self, key):
        seen = []
        while key not in seen:
            seen.append(key)
            if key in self._split:
                return key
            key = self._merge.get(key) or self._graph.get(key, key)
        # Either a fixed point or a loop of merges. A loop settles on its smallest key.
        return min(seen[seen.index(key):])


def resolve_event(event, resolver, ua_map, loader=None):
    """Return the non-human Identity behind an event, or None for humans and system rows.

    loader is {"principals": set, "items": set, "key": str}: activity by those principals on
    those items is Agent Ops watching itself, and is kept apart from their other work.
    """
    kind, raw = normalize_user_id(event.get("UserId"))
    if kind == "system":
        return None
    family = ua_map.family(event.get("UserAgent"))
    base = resolver.resolve(raw)
    owner = raw if kind == "user" else None

    if loader and family != INTERACTIVE and (raw in loader["principals"] or base in loader["principals"]):
        if any(str(event.get(k) or "").lower() in loader["items"] for k in ITEM_KEYS):
            return Identity(f"{loader['key']}|{LOADER}", raw, LOADER, owner, family)

    if kind == "principal" and resolver.person(raw):
        return Identity(base, raw, BACKGROUND, resolver.person(raw), family)
    if kind == "principal":
        return Identity(base, raw, "Service principal", None, family)
    if family in (INTERACTIVE, UNKNOWN_CLIENT):
        return None
    candidate = f"{raw}|{family}"
    return Identity(resolver.resolve(candidate), candidate, "User + client", owner, family)
