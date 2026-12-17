# Agent Ops for Fabric: design spec

- **Date:** 2026-12-16
- **Status:** Draft for Tommy's review. No code exists yet.
- **Owner:** Tommy Puglia (Puglia BI Consulting)
- **Deadline:** First working version by Monday 2026-12-21 (Explicit Measures Secret Santa episode). The recipient is Mike Carlo.

## 1. What this is

Agent Ops is an installer that builds a "monthly active agents" app inside your own Microsoft Fabric workspace.

One command creates a lakehouse, two notebooks, a pipeline, a small database, a semantic model and a Fabric app. The pipeline loads the tenant's Fabric activity log every day. The app proposes which identities look like AI agents, asks a person to verify them, and then shows how many unique agents were active per day, week and month, split by what they touched (semantic model, report, lakehouse, notebook, pipeline), what they did (looked, built, ran, wrote data) and in which workspace.

Nothing is hosted by Puglia BI. All data stays in the tenant that installs it.

### Why it exists

On the Explicit Measures Podcast (episodes 567, 568, 569, 570, 576) Mike argued that "monthly active agents" should replace monthly active users as the metric software teams watch, and asked Microsoft to measure it. He also claimed there will be five to ten agents per person. Nobody can currently see that number for their own Fabric tenant. This project makes it visible.

Three of Mike's stated preferences shape the design:

1. **CLI first, then API, then UI** (episodes 571, 572, 575). Everything the app does must also work from the command line so an agent can drive it.
2. **Agents build the thing, they don't answer the question** (his most repeated line). The installer builds a deterministic pipeline, model and dashboard. No LLM sits in the metric path.
3. **Bring your own agent; don't spend capacity units on Copilot** (episodes 550, 560, 571). Nothing in version 1 calls an LLM.

## 2. Evidence this is feasible

On 2026-12-16 we pulled the Fabric activity log for the pugliabi.com tenant for 2026-12-15 and the first part of 2026-12-16 through the admin `activityevents` API, using a service principal. 1,481 events came back. An anonymised sample of 85 of them is in `tests/fixtures/sample_activity_events.json`.

What the real rows showed:

| Finding | Detail | Consequence for the design |
|---|---|---|
| The log records surface, action and workspace | Each event has `Activity`, an object type (`ObjectType` or `ArtifactKind`), `WorkspaceId`, and usually a workspace and item name | The surface, action and workspace slices are possible from this one source |
| One service principal appears under three identities | Its app (client) ID with `UserType` 6, its object ID with `UserType` 0, and `app:<appId>@<tenantId>` with `UserType` 0 | Identity resolution is mandatory (section 6) |
| `UserType` cannot be trusted alone | 688 of that principal's 799 events were typed 0, the same as a regular user | Detect non-humans by the shape of `UserId`, not by `UserType` |
| Scheduled jobs and agent sessions share an identity | Most of the 799 events were scheduled notebook and pipeline runs; a short burst was an agent reading, exporting and editing one notebook | The registry labels each identity Agent or Automation and flags mixed ones (section 7) |
| Automation hides under human accounts | 563 of one user's 577 events were Power Automate flows; only `UserAgent` (`azure-logic-apps/... microsoft-flow/...`) reveals it | `UserAgent` families create extra candidates under a human owner |
| `UserAgent` is blank on most service principal REST calls | Only OneLake file operations carried one (`OneLakeClient/...`, `Python-urllib/3.10`) | `UserAgent` cannot separate two tools sharing one identity. The guidance is one identity per agent |
| Lakehouse file events have IDs but no names | `WorkSpaceName` and item name are missing; `WorkspaceId` and `ObjectId` are present | Join to a workspace and item list to recover names |
| `ObjectId` is sometimes a name, not a GUID | Seen on dataset and scorecard events | Treat `ObjectId` as text; prefer `ItemId`, `ArtifactId`, `DatasetId`, `ReportId` when present |
| Notebook session events have no user | `StartRunNotebook`, `ConfigureNotebook`, `StopNotebookSession` arrive with `UserId` "Unknown" | Exclude them; attribute notebook runs through `RunArtifact` |
| `Workload` is always "PowerBI" | Even for lakehouse and notebook events | Do not use `Workload` to derive the surface |

Not seen in this sample, so unproven: an agent viewing a report, the Power BI MCP audit operations (`ReadByPowerBIMCP`, `ModifiedByPowerBIMCP`, which Microsoft documents), and any query text.

## 3. User flow

1. **Install.** A person runs `python install.py` and answers its questions; an agent runs `agent-ops init`. The command creates the Fabric items (section 4), backfills the available history, and prints a link to the app.
2. **Connect.** The installer checks that the identity can read the activity log and, optionally, look up names in Microsoft Entra. If a permission is missing it stops and names the exact tenant setting or consent needed (section 10).
3. **Suggest.** The app (or `agent-ops candidates`) lists every identity that looks non-human, with evidence and a suggested label.
4. **Verify.** The person ticks the real agents and gives each a name, an owner and the tool behind it. Duplicate identities are shown already merged, and can be merged or split by hand.
5. **Dashboard.** The app shows daily, weekly and monthly active agents with the slices. The pipeline keeps it current every day.

## 4. What gets installed

All items go into one workspace chosen at install time. Names follow the `<Name>_<Suffix>` convention.

| Item | Type | Purpose |
|---|---|---|
| `AgentOps_LH` | Lakehouse | Raw events, cleaned events, dimensions, daily fact |
| `Load_AgentOps_NB` | Notebook | Pulls activity events and the workspace and item list into the lakehouse |
| `Transform_AgentOps_NB` | Notebook | Resolves identities, classifies events, builds dimensions and the daily fact |
| `AgentOps_Daily_PL` | Pipeline | Runs Load then Transform once a day; also runs on demand after a verify |
| `AgentOps_DB` | SQL database in Fabric | The agent registry and app settings (the only tables people write to) |
| `AgentOps_SM` | Semantic model (Direct Lake on `AgentOps_LH`) | All metric definitions |
| `AgentOps_Report` | Power BI report | The dashboard as a standard report; also the fallback if the app slips |
| `Agent Ops` | Fabric app (Rayfin) | Setup checklist and dashboard |

The installer records the IDs of everything it created in `AgentOps_DB.app_settings` and in a local `.agent-ops/state.json`, so `init` is safe to run twice and `uninstall` knows what to remove.

The identity that runs the daily pipeline will itself appear in the activity log. The installer pre-registers it as an Automation named "Agent Ops loader" so it never shows up as an unreviewed identity.

## 5. Data sources

### Version 1

1. **Fabric activity events** (`GET https://api.powerbi.com/v1.0/myorg/admin/activityevents`). One UTC day per request, paged with `continuationUri`. Events can arrive up to an hour late, so every run re-pulls the trailing two days and merges on the event `Id`.
2. **Workspace and item list** (Fabric REST `workspaces` and `workspaces/{id}/items`, or the admin equivalents when the identity has them). Used only to put names on IDs.
3. **Microsoft Entra directory lookup** (Microsoft Graph `servicePrincipals`), optional. Gives each service principal's display name, app ID and object ID so the three identity forms can be merged automatically, and tells us whether Entra already classifies it as an agent identity.

### Later, not in version 1

- Entra sign-in logs (which client app a user signed in through; the `agentSignIn` event type).
- OneLake diagnostics (data reads, with `executingPrincipalType` and `originatingApp`).
- Workspace monitoring (semantic model query text, `ApplicationName`).
- Token usage exports from Cursor, Claude, Grok and GitHub Copilot.

## 6. Identity resolution

All of this lives in one dependency-free Python module (`agent_ops/core/identity.py`) that both the CLI and the Transform notebook use.

**Step 1: normalise `UserId` into a kind and a raw key.**

| `UserId` looks like | Kind | Raw key |
|---|---|---|
| `app:<guid>@<guid>` | principal | the first GUID |
| a bare GUID | principal | that GUID |
| contains `@` and is not `app:`-prefixed | user | the UPN, lower-cased |
| `System`, `Unknown`, empty or null | system | none; the event is excluded from all metrics |

**Step 2: collapse aliases into one principal.** A table `dim_principal_alias(alias_key, principal_key)` maps every raw key to a single `principal_key`.

- With the Graph lookup: every service principal's app ID and object ID map to the same `principal_key` (the object ID).
- Without it: each raw GUID starts as its own principal. The candidate list proposes merges when two GUID principals are active in the same workspaces within the same hours, and the person confirms. Manual merges and splits are stored in `AgentOps_DB.alias_override` and always win.

**Step 3: split human accounts by user agent family.** A user's events are tagged with a family from `maps/user_agent_map.csv` (regex to family). Seed rows:

| Pattern | Family |
|---|---|
| `azure-logic-apps` or `microsoft-flow` | Power Automate flow |
| `Python-urllib`, `python-requests`, `aiohttp`, `curl`, `node`, `okhttp`, `Go-http-client` | Script or SDK |
| `OneLakeClient` | Spark or OneLake client |
| `Mozilla`, `Power%20BI`, `PowerBI` | Interactive (human) |
| blank | Unknown client |

A user plus a non-interactive family becomes its own candidate identity (`principal_key` = `<upn>|<family>`), owned by that user. Interactive and unknown-client events on a user account stay human and are not stored beyond the raw layer.

`UserType` is kept as a column but no rule depends on it.

## 7. Candidates and the registry

### Evidence shown for each candidate

- Identity type: service principal, Entra agent identity, or user-plus-client-family.
- Display name (from Graph when available), and all aliases.
- Events in the last 30 days, first seen and last seen.
- Surfaces, actions and workspaces touched.
- **Rhythm score:** the share of its events that fall in hour-of-day slots which repeat on at least half of its active days. High means scheduled; low means bursty.

### Suggested label (rules, in order)

1. Entra says it is an agent identity → **Agent**.
2. It is the identity that runs `AgentOps_Daily_PL` → **Automation** (pre-registered).
3. User plus "Power Automate flow" family → **Automation**.
4. Rhythm score at or above 0.8 and no build actions → **Automation**.
5. Any definition reads or builds (`ItemDefinitionExported`, `UpdateArtifact`, `CreateArtifact` and similar) outside its repeating slots → **Agent**.
6. Both a high-rhythm block and bursty build activity → **Mixed**, with the advice to split it into two identities.
7. Otherwise → **Unsure**.

These are suggestions only. Nothing counts as an agent until a person verifies it.

### Registry (`AgentOps_DB`)

`principal_registry`

| Column | Notes |
|---|---|
| `principal_key` | Primary key |
| `label` | `Agent`, `Automation`, `Human`, `Ignore`, or null for unreviewed |
| `agent_name` | Friendly name |
| `owner_upn` | The person responsible; drives "agents per person" |
| `tool` | Free text: Claude Code, Grokbot, GitHub Copilot, custom, and so on |
| `suggested_label`, `suggested_reason` | Written by the Transform notebook |
| `verified_by`, `verified_at` | Audit trail |

`alias_override(alias_key, principal_key, action)` where action is `merge` or `split`.

`app_settings(key, value)` for time zone, retention days and installed item IDs.

An identity labelled **Mixed** is stored as `Agent` with a `mixed` flag so its activity still counts, and the app keeps showing the split advice.

## 8. Classifying events

Also one dependency-free module (`agent_ops/core/classify.py`) driven by two CSV maps, so new activity names are a data change, not a code change.

### Surface (`maps/surface_map.csv`)

Derived from the first non-empty of `ObjectType`, `ArtifactKind`, `ItemType`.

| Source value | Surface |
|---|---|
| `Dataset`, `Model`, `SemanticModel` | Semantic model |
| `Report` | Report |
| `Lakehouse` | Lakehouse |
| `SynapseNotebook`, `Notebook` | Notebook |
| `Pipeline`, `DataPipeline` | Pipeline |
| `Dashboard` | Dashboard |
| `Warehouse`, `SQLEndpoint` | Warehouse |
| `SQLDatabase` | SQL database |
| anything else | `Other: <value>` |
| nothing present | Unknown, unless the activity map supplies a surface |

### Action (`maps/activity_map.csv`)

Four actions: **Looked**, **Built**, **Ran**, **Wrote data**. Explicit rows first, then prefix rules.

Explicit rows confirmed from real data:

| Activity | Action | Surface override |
|---|---|---|
| `ReadArtifact` | Looked | |
| `ItemDefinitionExported` | Looked | |
| `ConnectFromExternalApplication` | Looked | Semantic model |
| `GetRefreshExecutionMetricsForSemanticModel` | Looked | Semantic model |
| `ViewReport` | Looked | Report |
| `UpdateArtifact` | Built | |
| `RunArtifact` | Ran | |
| `RefreshDataset` | Ran | Semantic model |
| `CreateFile`, `RenameFileOrDirectory`, `DeleteFileOrBlob` | Wrote data | Lakehouse |
| `ReadByPowerBIMCP` | Looked | Semantic model |
| `ModifiedByPowerBIMCP` | Built | Semantic model |
| `StartRunNotebook`, `ConfigureNotebook`, `StopNotebookSession`, `MountStorageByMssparkutils` | Excluded | |

Prefix rules for everything else:

| Activity starts with | Action |
|---|---|
| `View`, `Get`, `Read`, `List`, `Export`, `Download` | Looked |
| `Create`, `Update`, `Edit`, `Delete`, `Rename`, `Import`, `Publish`, `Deploy` | Built |
| `Run`, `Start`, `Refresh`, `Execute`, `Cancel` | Ran |
| no match | Other |

Events classified `Other` still count toward "active", and their activity names are listed on an "Unmapped activities" panel so the map can be extended. The two MCP operations also set a boolean `via_mcp` on the event.

## 9. Data model

### Lakehouse tables (`AgentOps_LH`)

| Table | Grain | Notes |
|---|---|---|
| `bronze_activity_events` | One row per event `Id` | Raw JSON string plus `event_id`, `creation_time_utc`, `load_ts`. Merged on `event_id`. Retained for `retention_days` (default 90) |
| `bronze_items` | One row per item per load | Workspace and item names |
| `silver_events` | One row per non-human, non-excluded event | Parsed columns, `principal_key`, `surface`, `action`, `via_mcp`, `workspace_id`, `item_key`, `event_date` in the configured time zone. No client IP |
| `dim_principal` | One row per principal | Registry columns joined in, plus `identity_type`, `display_name`, `is_verified_agent` |
| `dim_principal_alias` | One row per alias | |
| `dim_workspace`, `dim_item`, `dim_date` | Usual dimensions | `dim_item` carries item name and surface |
| `fact_agent_activity_daily` | date × principal × workspace × item × surface × action | `event_count` |

Human interactive events never leave bronze. `ClientIP` is dropped at silver.

### Semantic model (`AgentOps_SM`)

A star around `fact_agent_activity_daily` with `dim_principal`, `dim_workspace`, `dim_item`, `dim_date`, and small `dim_surface` and `dim_action` tables.

Core measures (names are final; DAX is written at build time):

| Measure | Definition |
|---|---|
| `Active Agents` | Distinct `principal_key` where `dim_principal[label]` = "Agent", over whatever dates are in filter context |
| `Daily Active Agents` | `Active Agents` for the last loaded day |
| `Weekly Active Agents` | `Active Agents` over the 7 days ending on the last loaded day |
| `Monthly Active Agents` | `Active Agents` over the 30 days ending on the last loaded day |
| `Active Principals` | Distinct non-human `principal_key`, any label |
| `Unreviewed Identities` | Distinct `principal_key` with a null label |
| `Active Automations` | Same as `Active Agents` for label "Automation" |
| `Agents per Person` | `Active Agents` divided by distinct `owner_upn` among them |
| `Stickiness` | Average `Daily Active Agents` across the period divided by `Monthly Active Agents` |
| `Agent Events` | Sum of `event_count` for verified agents |

Rules that keep the numbers honest:

- Headline cards use the rolling 7 and 30 day measures. Trend charts by day, week or month use `Active Agents` in the chart's own date context.
- Distinct counts are never summed across surfaces, actions or workspaces. One agent that touches three surfaces is one active agent in the total and one in each of the three slices.
- An agent is active on a day if it has at least one non-excluded event that day, including events classified `Other`.

## 10. Permissions and prerequisites

| Need | For | If missing |
|---|---|---|
| A Fabric capacity-backed workspace and rights to create items in it | Everything | Stop with a clear message |
| Read access to the admin activity log: a Fabric administrator, or a service principal in the security group allowed by the tenant setting "Service principals can access read-only admin APIs" | Loading events | Stop and name the setting |
| Microsoft Graph `Application.Read.All` with admin consent | Naming and auto-merging identities | Continue without it; identities show as GUIDs and merges are manual |

**How the daily notebook authenticates.** Preferred: the notebook requests a Power BI token for the identity the pipeline runs as (`notebookutils.credentials.getToken("pbi")`), so no secret is stored. Fallback: a service principal whose secret is read from Azure Key Vault with `notebookutils.credentials.getSecret`. A secret is never written into a notebook, the repo, or the lakehouse.

**How the CLI authenticates.** Interactive browser sign-in by default; service principal through `AGENT_OPS_TENANT_ID`, `AGENT_OPS_CLIENT_ID`, `AGENT_OPS_CLIENT_SECRET` environment variables for agents and CI.

## 11. Command line

Python package `agent-ops`, one entry point. Every command accepts `--json` for agents.

| Command | Does |
|---|---|
| `agent-ops setup` | Guided install, started by `python install.py`: sign-in, permission check, workspace list, options, confirmation, then `init`. Needs a terminal |
| `agent-ops init --workspace <name or id>` | Creates or repairs all items, backfills history, prints the app link |
| `agent-ops doctor` | Checks permissions and item health; prints exactly what to fix |
| `agent-ops refresh [--days N]` | Runs the pipeline now |
| `agent-ops candidates` | Lists candidates with evidence and suggested labels |
| `agent-ops verify <principal> --label Agent --name "..." --owner <upn> --tool "..."` | Writes one registry row |
| `agent-ops merge <alias> <principal>` / `agent-ops split <alias>` | Alias overrides |
| `agent-ops metrics [--by surface,action,workspace] [--period day,week,month]` | Prints the same numbers the dashboard shows, by querying `AgentOps_SM` |
| `agent-ops uninstall` | Removes the items it created, after confirmation |

`AGENTS.md` at the repo root documents these commands for agents in one page.

## 12. The Fabric app

Two screens, both reading and writing through the same registry and semantic model as the CLI.

**Setup checklist.** One row per candidate: suggested label, evidence, aliases. Controls: label, name, owner, tool, merge, split. A "Save and refresh" button writes the registry and triggers `AgentOps_Daily_PL`.

**Dashboard.**

- Cards: Daily, Weekly and Monthly Active Agents; Active Principals; Unreviewed Identities; Agents per Person.
- Trend of active agents by day, with a week and month toggle.
- A matrix of agents by surface and action.
- Active agents by workspace.
- An agent detail view: what one agent touched, when, and its top items.
- An "Unmapped activities" panel.

The app queries `AgentOps_SM` for every number so the definitions exist in one place. `AgentOps_Report` shows the same content as a standard Power BI report.

## 13. Repo layout

```
fabric-agent-ops/
  README.md
  AGENTS.md
  pyproject.toml
  docs/superpowers/specs/2026-12-16-agent-ops-design.md
  src/agent_ops/
    cli.py
    auth.py
    fabric_client.py        # REST calls and long-running-operation polling
    graph_client.py
    installer.py            # creates and repairs items from fabric_items/
    registry.py             # reads and writes AgentOps_DB
    candidates.py           # evidence and suggestion rules
    core/
      identity.py           # pure functions, no dependencies
      classify.py           # pure functions, no dependencies
  maps/
    activity_map.csv
    surface_map.csv
    user_agent_map.csv
  fabric_items/
    notebooks/Load_AgentOps_NB.py
    notebooks/Transform_AgentOps_NB.py
    pipeline/AgentOps_Daily_PL.json
    sql/registry.sql
    semantic_model/         # TMDL
    report/                 # PBIR
  app/                      # Rayfin project
  tests/
    fixtures/sample_activity_events.json
    test_identity.py
    test_classify.py
    test_candidates.py
```

`core/` and `maps/` are the single source of truth for the logic. At install time the installer embeds their contents into `Transform_AgentOps_NB`, so the unit tests cover exactly the code that runs in Fabric.

## 14. Error handling

| Situation | Behaviour |
|---|---|
| Activity API returns 401 or 403 | Stop; `doctor` names the tenant setting and security group requirement |
| Activity API returns 429 or a 5xx | Retry with backoff; fail the run after five attempts, leaving earlier days intact |
| A day returns zero events | Record it as loaded and empty; do not treat it as an error |
| Late-arriving events | Covered by re-pulling the trailing two days and merging on `event_id` |
| Graph not consented | Continue; show GUIDs, mark names "unresolved", keep merges manual |
| Unknown activity or object type | Classify as `Other`; list it on the unmapped panel |
| `init` run twice | Reuse existing items by recorded ID; update definitions in place; never duplicate |
| Schema drift in events | Bronze stores raw JSON, so nothing is lost; silver parses only the columns it needs |
| Registry empty | Dashboard shows `Active Principals` and `Unreviewed Identities` and a prompt to verify; agent measures show zero |

## 15. Testing

- **Unit tests** on `core/identity.py`, `core/classify.py` and `candidates.py` using the fixture. The fixture must yield exactly one merged service principal from its three identity forms once the alias for its object ID is supplied, one Power Automate candidate under the user, and zero principals from `System` and `Unknown` rows.
- **Map tests** asserting every activity in the fixture classifies to a non-`Other` action.
- **Install smoke test** against a scratch workspace: `init`, `refresh`, `candidates`, `verify`, `metrics`, `uninstall`, with `init` run twice to prove it is idempotent.
- **Acceptance on the pugliabi.com tenant:** the Claude service principal appears once, not three times; the Power Automate flows appear as Automation under their owner; `Monthly Active Agents` from `agent-ops metrics` equals the dashboard card.

## 16. Scope and build order

Each milestone is usable without the next. Build in this order.

| Milestone | Contents | Needed for Monday |
|---|---|---|
| 1. Core logic | `core/`, maps, unit tests against the fixture | Yes |
| 2. Pipeline | `init` creating lakehouse, notebooks, pipeline; load and transform working end to end | Yes |
| 3. Registry and CLI | `AgentOps_DB`, `candidates`, `verify`, `merge`, `split`, `doctor` | Yes |
| 4. Model and report | `AgentOps_SM`, `AgentOps_Report`, `metrics` | Yes |
| 5. Fabric app | Setup checklist and dashboard | Target; the report is the fallback |
| 6. Graph enrichment | Names and automatic merging | Target |

**Out of scope for version 1:** sign-in logs, OneLake diagnostics, workspace monitoring, token usage, cost or capacity-unit attribution, any LLM call, multi-tenant hosting, alerting.

## 17. Technical checks to run before or during the build

These are unknowns, not open requirements. Each has a fallback so none blocks milestones 1 to 4.

| Check | Fallback if it fails |
|---|---|
| `notebookutils.credentials.getToken("pbi")` is accepted by the admin `activityevents` API for the pipeline's identity | Key Vault secret path (section 10) |
| How far back the activity API returns data (expected: about a month) | Backfill day by day until the API refuses; record the earliest day loaded |
| Creating a SQL database in Fabric and its tables through the REST API | Create the database by hand once and pass its ID to `init` |
| The Transform notebook reading the registry (through the database's OneLake copy or a direct SQL connection) | Whichever works; a direct connection with the notebook's token is the fallback |
| Deploying a Rayfin app from the CLI and having it read `AgentOps_SM` and write `AgentOps_DB` | Ship `AgentOps_Report` as the dashboard and keep verification in the CLI |
| Whether Graph marks Entra agent identities on the `servicePrincipals` response | Drop suggestion rule 1 |
| Whether the Power BI MCP operations appear in the activity log for this tenant | Keep the map rows; they simply never match |

## 18. Decisions already made

| Decision | Chosen | Why |
|---|---|---|
| Hosting | Installs into the user's own workspace | Audit data never leaves the tenant; no multi-tenant service to run |
| What counts as an agent | Only identities a person has verified | Counting every non-human identity would have labelled scheduled pipelines as agents |
| Suggestion engine | Rules, no LLM | Deterministic, free to run, and matches Mike's "build, don't answer" stance |
| First step | A CLI command, not the app | A Fabric app cannot install itself, and Mike wants CLI first |
| Period definitions | Rolling 7 and 30 days for the headline; chart context for trends | Matches how daily, weekly and monthly active users are normally reported |
| Mixed identities | Count as an agent, flag, and advise splitting | Keeps the number useful while nudging toward one identity per agent |
| Registry store | SQL database in Fabric | The app needs a read-write store, and it is the backend Mike uses for his own apps |
