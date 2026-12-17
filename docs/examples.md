# Examples

Copy-pasteable recipes. They assume that `agent-ops` is on your path and that you are in the folder you installed from: see [Run commands later](./getting-started.md#run-commands-later). The names are invented.

## Get your MAA

```
agent-ops metrics
```

This prints Monthly Active Agents (MAA) with the weekly and daily counts, Stickiness and the other headline numbers. [What MAA counts](./monthly-active-agents.md#what-counts).

## See what is waiting for a label

```
agent-ops candidates
```

Each identity comes with its key, a suggested label, the reason, and what it touched. Add `--all` to include the ones you have already labelled.

## Label an agent

```
agent-ops verify 3f2a --label Agent --name "Contoso Sales Agent" --owner alex@example.com --tool "Claude Code"
agent-ops refresh
```

`3f2a` is the start of a key. A full key, an alias or a name works too. Fields you leave out keep their value, so you can change the owner later:

```
agent-ops verify "Contoso Sales Agent" --label Agent --owner sam@example.com
```

## Keep a scheduled job out of the agent numbers

```
agent-ops verify <key> --label Automation --name "Nightly finance load"
agent-ops refresh
```

## Join two IDs that are the same agent

```
agent-ops merge <alias> "Contoso Sales Agent"
agent-ops refresh
```

Changed your mind? `agent-ops split <alias>` makes it stand alone again. In the app, **Undo** removes the merge.

## Answer a question

| Question | Command |
|---|---|
| What is our MAA? | `agent-ops metrics` |
| Is the number of active agents growing? | `agent-ops metrics --period week,month` |
| In which workspaces do those agents work? | `agent-ops metrics --by workspace` |
| Which agent does the most? | `agent-ops metrics --by agent` |
| Which parts of Fabric do agents work in? | `agent-ops metrics --by surface` |
| What did one agent work on, day by day? | `agent-ops metrics --agent "Contoso Sales Agent" --by surface,item --period day` |

The headline numbers and `--by` cover the last 30 loaded days. `--period` covers everything loaded.

`--by surface,action` prints two separate tables. For one table of surface against action, use the app or the report.

## Put your MAA in a script

```
agent-ops metrics --json
```

The result has three parts: `headline`, `slices` and `trend`. In PowerShell:

```powershell
(agent-ops metrics --json | ConvertFrom-Json).headline.'Monthly Active Agents'
```

A failed command exits with code 1 and prints `{"error": "..."}`.

## Load the last few days again

```
agent-ops refresh --days 5
```

Events are matched on their ID, so loading a day twice does not count it twice. The log goes back 27 days before today.

## Install from a script with a service principal

Set `AGENT_OPS_TENANT_ID`, `AGENT_OPS_CLIENT_ID` and `AGENT_OPS_CLIENT_SECRET` from your secret store, then:

```
agent-ops init --workspace "Contoso Agent Ops" --time-zone Europe/London --no-app --json
```

`--no-app` is there because the tool that deploys the app needs its own sign-in. The service principal needs a role in the workspace that can create items, and permission to read the activity log.

## Check the install

```
agent-ops doctor
```

It exits with code 1 if something is wrong, so a script can act on it.

## Teach it a new activity

Fabric adds activity names over time. Ones that Agent Ops does not know appear under **Unmapped activities** on the **Active agents** tab.

1. Add a row to [`maps/activity_map.csv`](../maps/activity_map.csv), for example `exact,SomeNewActivity,Built,Report,`.
2. Run `python install.py` again and choose the same workspace. This puts the new map in the notebooks and runs the pipeline.

Every run classifies the whole loaded history again, so older events change too. The columns are explained in [Configuration](./configuration.md#maps).
