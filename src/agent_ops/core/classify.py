"""What was done, to what. Pure functions, standard library only: embedded in Transform_AgentOps_NB."""

import csv
import io
from typing import NamedTuple

EXCLUDED = "Excluded"
OTHER = "Other"
UNKNOWN = "Unknown"


class Classified(NamedTuple):
    surface: str
    action: str
    via_mcp: bool


class Classifier:
    def __init__(self, activity_rows, surface_rows):
        self._exact = {r["activity"]: r for r in activity_rows if r["match"] == "exact"}
        self._prefix = [r for r in activity_rows if r["match"] == "prefix"]
        self._surfaces = {r["source_value"].lower(): r["surface"] for r in surface_rows}

    @classmethod
    def from_csv(cls, activity_text, surface_text):
        return cls(list(csv.DictReader(io.StringIO(activity_text))),
                   list(csv.DictReader(io.StringIO(surface_text))))

    def _row(self, activity):
        activity = activity or ""
        if activity in self._exact:
            return self._exact[activity]
        return next((r for r in self._prefix if activity.startswith(r["activity"])), None)

    def action(self, activity):
        row = self._row(activity)
        return row["action"] if row else OTHER

    def surface(self, event):
        row = self._row(event.get("Activity"))
        if row and row["surface"]:
            return row["surface"]
        value = next((event[k] for k in ("ObjectType", "ArtifactKind", "ItemType") if event.get(k)), None)
        if value is None:
            return UNKNOWN
        return self._surfaces.get(str(value).lower(), f"{OTHER}: {value}")

    def classify(self, event):
        """Return Classified, or None when the activity is excluded from all metrics."""
        row = self._row(event.get("Activity"))
        action = row["action"] if row else OTHER
        if action == EXCLUDED:
            return None
        return Classified(self.surface(event), action, bool(row and row["via_mcp"] == "1"))
