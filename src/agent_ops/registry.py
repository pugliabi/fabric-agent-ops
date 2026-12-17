"""Reads and writes AgentOps_DB, the only place people's decisions are stored."""

import json
import struct
import time

from .auth import SQL
from .resources import ITEMS

LABELS = ("Agent", "Automation", "Human", "Ignore", "Mixed")


class UnknownPrincipal(Exception):
    pass


def find_principal(rows, text):
    """Match a key, alias or name exactly, or else an unambiguous start of a key or alias."""
    wanted = text.strip().lower()

    def names(row):
        evidence = row.get("evidence") or {}
        every = (row["principal_key"], row.get("agent_name"), evidence.get("display_name"), *evidence.get("aliases", []))
        return [n.lower() for n in every if n]

    matches = [r for r in rows if wanted in names(r)] or \
              [r for r in rows if any(n.startswith(wanted) for n in names(r))]
    if not matches:
        raise UnknownPrincipal(f"No identity matches '{text}'. Run agent-ops candidates --all to list them.")
    if len(matches) > 1:
        raise UnknownPrincipal(f"'{text}' matches more than one identity: "
                               + ", ".join(r["principal_key"] for r in matches))
    return matches[0]


class Registry:
    def __init__(self, auth, server, database):
        self._auth, self._server, self._database, self._connection = auth, server, database, None

    def _connect(self):
        import mssql_python

        if self._connection is None:
            token = self._auth.token(SQL).encode("utf-16-le")
            packed = struct.pack(f"<I{len(token)}s", len(token), token)
            text = f"Server=tcp:{self._server};Database={self._database};Encrypt=yes;"
            for attempt in range(8):  # a new or idle database takes a while to accept logins
                try:
                    self._connection = mssql_python.connect(text, attrs_before={1256: packed})
                    break
                except mssql_python.Error:
                    if attempt == 7:
                        raise
                    time.sleep(10)
        return self._connection

    def query(self, sql, *params):
        cursor = self._connect().cursor()
        cursor.execute(sql, *params)
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def execute(self, sql, *params):
        connection = self._connect()
        cursor = connection.cursor()
        cursor.execute(sql, *params)
        count = cursor.rowcount
        connection.commit()
        return count

    def create_tables(self):
        for batch in (ITEMS / "sql/registry.sql").read_text("utf-8").split("\nGO"):
            if batch.strip():
                self.execute(batch)

    def settings(self):
        return {r["key"]: r["value"] for r in self.query("SELECT [key], value FROM dbo.app_settings")}

    def save_settings(self, values):
        for key, value in values.items():
            self.execute(
                "UPDATE dbo.app_settings SET value = ? WHERE [key] = ?; "
                "IF @@ROWCOUNT = 0 INSERT dbo.app_settings ([key], value) VALUES (?, ?);", value, key, key, value)

    def principals(self):
        rows = self.query("SELECT * FROM dbo.principal_registry")
        for r in rows:
            r["evidence"] = json.loads(r["evidence"]) if r["evidence"] else None
            r["verified_at"] = r["verified_at"].isoformat() if r["verified_at"] else None
            r["mixed"] = bool(r["mixed"])
        return sorted(rows, key=lambda r: -((r["evidence"] or {}).get("events_30d") or 0))

    def verify(self, principal, label, verified_by, name=None, owner=None, tool=None):
        """Label one identity. Fields left out keep their current value."""
        row = find_principal(self.principals(), principal)
        stored = "Agent" if label == "Mixed" else label
        self.execute(
            "UPDATE dbo.principal_registry SET label = ?, mixed = ?, agent_name = COALESCE(?, agent_name), "
            "owner_upn = COALESCE(?, owner_upn), tool = COALESCE(?, tool), verified_by = ?, "
            "verified_at = SYSUTCDATETIME() WHERE principal_key = ?",
            stored, int(label == "Mixed"), name, owner, tool, verified_by, row["principal_key"])
        saved = find_principal(self.principals(), row["principal_key"])
        saved.pop("evidence")
        return saved

    def override(self, alias, principal, action):
        alias = alias.strip().lower()
        self.execute("DELETE FROM dbo.alias_override WHERE alias_key = ?", alias)
        self.execute("INSERT dbo.alias_override (alias_key, principal_key, action) VALUES (?, ?, ?)",
                     alias, principal, action)
        return {"alias_key": alias, "principal_key": principal, "action": action}
