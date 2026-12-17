# Fixtures

## sample_activity_events.json

85 real events from the Fabric admin `activityevents` API, captured 2026-12-15 to 2026-12-16 and anonymised. Up to four events were kept for each distinct combination of identity form, user type, activity, object type and user agent.

### What was changed

- Every GUID was replaced with a random one, consistently, so joins still work.
- The one human account became `person@example.com`.
- Workspace, item, capacity and folder names became `Workspace_01`, `Item_01` and so on. Suffixes such as `_NB`, `_PL`, `_SM` were kept.
- `ObjectId` values that held a name instead of a GUID became `NamedObject_01` and so on.
- Power Automate workflow IDs and versions inside `UserAgent` were zeroed.
- `ClientIP`, `UserKey` and `DatasourceInformations` were removed.

### What is in it

| `UserId` | `UserType` | What it is |
|---|---|---|
| `fc132d0d-113d-417d-b0cb-c97d0fef7928` | 6 | A service principal, by app (client) ID |
| `app:fc132d0d-113d-417d-b0cb-c97d0fef7928@d23f0824-128b-4f33-8c5c-7fd0a6a3a450` | 0 | The same service principal, app-prefixed form |
| `907a70c3-1012-4037-b64c-e4228c38fb29` | 0 | The same service principal, by object ID |
| `person@example.com` | 0 | A human. Most events are Power Automate flows (see `UserAgent`); a few are a browser and the mobile app |
| `Unknown` | 0 | Notebook session events with no user |
| `System` | 4 | System events |
| `"None"` (the string) | 6 | Two events with no user |

The first three rows are one identity. Nothing in the events links the app ID to the object ID, so tests must supply that alias (`907a70c3-…` maps to the same principal as `fc132d0d-…`), as a Microsoft Graph lookup would in production.

### Known quirks to preserve

- `Workload` is `PowerBI` on every event, including lakehouse and notebook events.
- Lakehouse file events (`CreateFile`, `RenameFileOrDirectory`, `DeleteFileOrBlob`) have a `WorkspaceId` and `ObjectId` but no workspace or item name.
- `UserAgent` is empty on most service principal REST calls.
