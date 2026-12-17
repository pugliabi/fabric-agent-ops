# Agent Ops for Fabric

An installer that builds a "monthly active agents" app inside your own Microsoft Fabric workspace.

One command creates a lakehouse, two notebooks, a pipeline, a small database, a semantic model and a Fabric app. The pipeline loads your tenant's Fabric activity log every day. The app proposes which identities look like AI agents, asks you to verify them, and then shows how many unique agents were active per day, week and month, split by what they touched, what they did, and in which workspace.

Your data stays in your tenant. Nothing is hosted elsewhere.

## Install

You need Python 3.11 or later, a workspace on a Fabric capacity, and an account that can read the tenant's activity log (a Fabric administrator, or a service principal allowed by the tenant setting "Service principals can access read-only admin APIs"). The app also needs Node.js 22; without it you get the Power BI report instead.

```
git clone https://github.com/pugliabi/fabric-agent-ops.git
cd fabric-agent-ops
pip install .
agent-ops init --workspace "<name or id>" --time-zone America/New_York
```

`init` signs you in through the browser, creates everything, loads the history Fabric still has (about 28 days) and prints a link. It takes about five minutes. Run it again at any time to repair or update the items; it never creates duplicates.

Then label what it found, either in the app or here:

```
agent-ops candidates
agent-ops verify <key> --label Agent --name "Claude" --owner you@company.com --tool "Claude Code"
agent-ops refresh
agent-ops metrics --by surface,action,workspace --period week
agent-ops metrics --agent "Claude" --by surface,item --period day
```

Nothing counts as an agent until a person has labelled it.

## What you see

| Tab in the app | Page in the report | Shows |
|---|---|---|
| Active agents | Monthly active agents | How many agents were active per day, week and month |
| Total usage | Total agent usage | Everything all agents did: events over time by workload, and by action, agent, workspace and item |
| Agent detail | Agent detail | The same for the one agent you pick |
| Review identities | Identities to review | What still needs a label |

## How the numbers work

- **Active** means at least one event in the activity log.
- **Daily, weekly and monthly** cards cover 1, 7 and 30 days, ending on the last complete day in your time zone.
- **One agent counts once** in a total, even if it appears in several surfaces, actions or workspaces. The slices do not add up, on purpose.
- **Usage** counts events, so its slices do add up. One task can log many events: writing a table to a lakehouse logs one for each file.
- **Mixed** is one identity that both follows a schedule and works like an agent. It counts as an agent, and the advice is to give the agent its own identity.

## What it cannot see

- An agent that uses a person's own sign-in and sends no client name looks like that person. Give each agent its own identity.
- Two tools sharing one service principal are one identity.
- Interactive activity by people is kept only in the raw table, for `retention_days` (default 90). It is never classified or shown.

## Who can do what

The daily pipeline runs as whoever installed it, so use an account that will stay. Opening the app requires access to the app, the semantic model and `AgentOps_DB`; labels are saved under the signed-in person's own permissions. "Save and refresh" starts the pipeline as the app's owner.

## Develop

```
pip install -e .[dev]
pytest
cd app && npm ci && npx tsc --noEmit && npm test
```

The logic in `src/agent_ops/core/`, `src/agent_ops/candidates.py` and `maps/` is embedded in the Fabric notebooks at install time, so the tests cover the code that runs there. To recognise a new activity or object type, add a row to `maps/` and run `agent-ops init`.

- Design: [`docs/superpowers/specs/2026-12-16-agent-ops-design.md`](docs/superpowers/specs/2026-12-16-agent-ops-design.md)
- Build decisions: [`docs/superpowers/plans/2026-12-16-agent-ops.md`](docs/superpowers/plans/2026-12-16-agent-ops.md)

## Licence

[MIT](LICENSE)
