# How It Works

Agent Ops reads the activity log that Fabric already keeps, works out who was behind each event, and counts the identities that a person has confirmed as agents. The result is your [Monthly Active Agents (MAA)](./monthly-active-agents.md).

![How Agent Ops works: the activity log goes through two notebooks into a lakehouse and a semantic model, which feeds the app and the report. Labels come from a database](images/how-it-works.png)

## What gets installed

Everything is in the workspace you chose.

| Item | Type | Job |
|---|---|---|
| `AgentOps_Daily_PL` | Pipeline | Runs the two notebooks every day at 06:00 UTC |
| `Load_AgentOps_NB` | Notebook | Copies the activity log, and the names of workspaces and items, into the lakehouse |
| `Transform_AgentOps_NB` | Notebook | Works out who did what, and rebuilds the tables behind the numbers |
| `AgentOps_LH` | Lakehouse | Holds the events and those tables |
| `AgentOps_DB` | SQL database | The registry: your labels, merges, splits and settings |
| `AgentOps_SM` | Semantic model | Every measure, read straight from the lakehouse (Direct Lake) |
| `AgentOps_Report` | Power BI report | The numbers as a report |
| `Agent Ops` | Fabric app | The numbers, and the place to label identities. Optional |

## What happens every day

1. **Load** copies today's events and those of the two days before, because events can arrive late. It matches them on their ID, so nothing is counted twice. Days older than the retention setting are removed.
2. **Transform** reads all the events it has, your labels from the database, and the maps. It rebuilds every table, so a new label or a new map row also applies to the past.
3. The semantic model is refreshed to use the new tables, and the app and the report show the new numbers.

Names from Microsoft Graph are the one thing the daily run does not update. A notebook is not allowed to read them, so the command line fetches them during `init` and `refresh`.

## Who is behind an event

| The event comes from | It becomes |
|---|---|
| A service principal | An identity |
| A person's account, through a Power Automate flow, a script or a Spark or OneLake client | A separate identity owned by that person |
| A person's background jobs, logged under an ID instead of a name | A separate identity owned by that person, if Microsoft Graph is available. Otherwise it looks like a service principal |
| A person working in the browser or in Power BI | Left out |
| A person's account, through a client Agent Ops does not recognise | Left out, as if the person did it |
| Fabric itself | Left out |

What is left out stays in the raw table for the retention period, and is never classified or shown.

One service principal can appear in the log under several IDs. With Microsoft Graph these are joined automatically. Without it, Agent Ops proposes matches and you confirm them.

The daily load's own activity on Agent Ops items is kept apart as "Agent Ops loader" and labelled Automation, so it does not inflate your numbers.

## Suggested labels

The rules run in this order, and the first match wins. "Scheduled" is the share of events in hours that repeat: an hour repeats if it has events on at least half of the active days, and on at least two. "Agent-like changes" are definition reads and builds outside those hours.

| Rule | Suggestion |
|---|---|
| Microsoft Entra says it is an agent identity | Agent |
| It is the Agent Ops loader | Automation |
| It is a Power Automate flow under a person's account | Automation |
| At least 80% scheduled, and it never builds anything | Automation |
| At least 50% scheduled, with agent-like changes | Mixed |
| Any agent-like changes | Agent |
| None of the above | Unsure |

They are suggestions only. The evidence covers the last 30 days.

## What was done, to what

Each event gets one **surface** (also called workload) and one **action**.

- **Surfaces**: semantic model, report, lakehouse, notebook, pipeline, warehouse, SQL database, data agent and others.
- **Actions**: **Looked** (read or exported), **Built** (created, changed or deleted something), **Ran** (started, refreshed or cancelled), **Wrote data** (changed files in a lakehouse), and **Other** (not recognised yet).

A few activities that only record notebook session housekeeping are left out of every number. The lists are in [`maps/`](../maps).

## What the numbers mean

| Measure | Meaning |
|---|---|
| **Monthly Active Agents (MAA)** | Agents with at least one event in the 30 days ending on the last complete day. [More about MAA](./monthly-active-agents.md) |
| Weekly Active Agents (WAA) | The same for the 7 days ending on that day |
| Daily Active Agents (DAA) | The same for that day alone |
| Active Principals | Active non-human identities, with or without a label. Those labelled Human are left out |
| Unreviewed Identities | Active identities without a label |
| Active Automations | Active identities labelled Automation |
| Agents per Person | Active agents divided by the number of different owners |
| Stickiness | Average daily active agents divided by monthly active agents. Near 100% means the same agents work every day |
| Agent Events | Events by agents |
| Agent Active Days | Days on which an agent did something |
| Agent Workspaces, Agent Items | Different workspaces and items that agents touched |

**The last complete day** is the last day in your time zone that was loaded from start to finish. Today is never complete, so the cards run up to yesterday at best.

**Agent counts do not add up, and events do.** An agent that worked in three workspaces is one agent in the total and one in each workspace. An event happened in one place, so events can be added.

**More events does not mean more work.** One task can log many events. Writing a table to a lakehouse logs one for each file.

## What it cannot see

- An agent that uses a person's own sign-in and sends no client name looks like that person. Give each agent its own identity.
- Two tools that share one service principal are one identity.
- Anything Fabric does not write to its activity log.

## Where your data goes

The activity log, the labels and the numbers stay in your workspace. The command line and the notebooks call Microsoft's own services: Fabric, Power BI, OneLake, Microsoft Graph and Microsoft Entra sign-in. `install.py` and the app's deployment also download open-source packages from PyPI and npm.

The raw events hold what Fabric logged, including people's sign-in names and IP addresses. Choose a workspace whose members are allowed to see that. The IP address is not copied to any other table.
