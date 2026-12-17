# Monthly Active Agents (MAA)

**Monthly Active Agents (MAA) is the number of different AI agents that did something in your Fabric tenant in the last 30 days.** It is the main number in Agent Ops: the first card in the app, the first page of the report, and the reason the rest exists.

![The Active agents tab, with Monthly Active Agents as the first card](images/app-active-agents.png)

The names and numbers in the picture are invented sample data.

## Why count agents by the month

Software teams have long used monthly active users (MAU) to see whether people use a product. Agents now do work in Fabric too: they read semantic models, build reports and run notebooks. A count of users does not show them. MAA asks the same question about agents.

- **It counts agents, not activity.** One busy agent can log thousands of events. It still counts as one.
- **It counts agents at work, not agents that exist.** A service principal nobody uses does not count.
- **It can be compared over time.** Each result covers 30 days, so a quiet weekend does not change it much.

## What counts

All four must be true:

| Rule | What it means |
|---|---|
| It is an agent | A person labelled the identity Agent or Mixed. A [suggestion](./how-it-works.md#suggested-labels) alone does not count |
| It was active | At least one event in the Fabric activity log |
| It was in the last 30 days | The 30 days ending on the last complete day in your time zone |
| It is counted once | However many events, days, workspaces or items it has |

People, schedules, flows and unlabelled identities are not in MAA. **Unreviewed Identities**, on the same tab, shows how many active identities still need a label. If it is not zero, your MAA may be too low.

## Where to see it

| Place | How |
|---|---|
| The app | **Active agents**, first card |
| The Power BI report | The page **Monthly active agents** |
| The command line | `agent-ops metrics` |
| A script | `agent-ops metrics --json`, then `headline` > `Monthly Active Agents` |
| Your own report | The measure `[Monthly Active Agents]` in `AgentOps_SM` |

## Get your first MAA

1. [Run the setup](./getting-started.md#run-the-setup). The first run loads the history Fabric still has, about 28 days.
2. [Label your agents](./getting-started.md#label-your-first-agent). MAA is 0 until you do.
3. Press **Save and refresh**, or run `agent-ops refresh`. A few minutes later MAA covers all the history that was loaded, not only the days after you labelled.

## Read it with the other numbers

| Number | Question it answers |
|---|---|
| Weekly Active Agents (WAA) | How many agents were active in the last 7 days? |
| Daily Active Agents (DAA) | How many were active on the last complete day? |
| Stickiness | Do the same agents work every day? It is the average DAA divided by MAA. Near 100% means they do |
| Agents per Person | How many active agents are there for each person who owns one? |
| Agent Events | How much was logged? See **Total usage** |

Stickiness is in `agent-ops metrics` and the semantic model, not in the app. For example, with an MAA of 10 and 4 agents active on an average day, it is 40%.

## Why it changed

| What you see | Usual reason |
|---|---|
| It jumped right after labelling | A label also applies to the past, so an agent that was already active now counts |
| It fell by one or two | An agent has done nothing for 30 days, or two identities were merged into one |
| It grew, but events did not | New agents that do little so far |
| Events grew, but it did not | The same agents are doing more. Open **Agent detail** to see which |
| It differs from the **Month** trend | The card covers the last 30 days. The trend groups by calendar month, so the current month is not complete |

## What it does not tell you

- **Agents it cannot see.** An agent that uses a person's own sign-in and sends no client name looks like that person. Two agents that share a service principal count as one. [Give each agent its own identity](./how-it-works.md#what-it-cannot-see).
- **Whether the work was useful.** MAA says that agents were active, not that the results were good.
- **Activity outside Fabric.** Only what Fabric writes to its activity log is counted.
- **A sum of its parts.** An agent that works in three workspaces is one agent in each and one in the total, so MAA by workspace does not add up to MAA.

## Report it

When you share the number, give the date and the number still unreviewed with it, for example:

> Monthly Active Agents: 6, for the 30 days to Nov 30. 3 identities not reviewed yet.

In PowerShell:

```powershell
$m = (agent-ops metrics --json | ConvertFrom-Json).headline
"MAA: $($m.'Monthly Active Agents'), up to $(([datetime]$m.'Last Loaded Day').ToString('MMM d')). $($m.'Unreviewed Identities') not reviewed yet."
```

## Next steps

- [Getting Started](./getting-started.md): install Agent Ops and label your first agent
- [How It Works](./how-it-works.md): how identities are recognised, and what every measure means
- [Examples](./examples.md): more questions and the commands that answer them
