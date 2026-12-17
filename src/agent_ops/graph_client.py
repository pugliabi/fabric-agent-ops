"""Optional Microsoft Entra lookup: names, and the link between app ID and object ID."""

from collections import Counter

from .auth import GRAPH

BY_ID = "https://graph.microsoft.com/v1.0/directoryObjects/getByIds?$select=id,userPrincipalName"
URL = "https://graph.microsoft.com/v1.0/servicePrincipals?$select=id,appId,displayName,servicePrincipalType&$top=999"


def to_principals(service_principals):
    """Reduce Graph objects to what identity resolution needs."""
    # An app ID shared by several principals cannot identify any one of them.
    uses = Counter(sp.get("appId") for sp in service_principals)
    return [{
        "object_id": sp["id"],
        "app_id": sp.get("appId") if uses[sp.get("appId")] == 1 else None,
        "display_name": sp.get("displayName") or sp["id"],
        "is_agent_identity": sp.get("@odata.type") == "#microsoft.graph.agentIdentity",
    } for sp in service_principals]


def fetch_principals(client):
    """Every service principal in the tenant. Raises FabricError when consent is missing."""
    found, url = [], URL
    while url:
        page = client.get(url, scope=GRAPH)
        found += page["value"]
        url = page.get("@odata.nextLink")
    return to_principals(found)


def fetch_people(client, guids):
    """Which of these GUIDs are people. Scheduled runs log a person's object ID instead of their UPN."""
    people = []
    for start in range(0, len(guids), 1000):  # the most Graph accepts at once
        found = client.request("POST", BY_ID, scope=GRAPH,
                               json={"ids": guids[start:start + 1000], "types": ["user"]}).json()["value"]
        people += [{"object_id": p["id"], "app_id": None, "display_name": p["userPrincipalName"].lower(),
                    "is_agent_identity": False, "is_user": True} for p in found if p.get("userPrincipalName")]
    return people
