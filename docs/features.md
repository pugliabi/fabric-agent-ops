# Features

Agent Ops measures [Monthly Active Agents (MAA)](./monthly-active-agents.md) and shows what is behind the number. There are three ways to look at it: a Fabric app, a Power BI report and a command line. This page covers each one, grouped by what you want to know. Every name and number in the pictures is invented sample data.

## Guided setup: install it by answering questions

![The guided setup in a terminal, showing the sign-in choices and the numbered list of workspaces](images/setup-terminal.png)

`python install.py` walks through seven steps: check this computer, sign in, check permission, choose a workspace, options, confirm, install. It checks what it can before it creates anything, so a missing permission or a workspace without a capacity shows up before the install starts.

- **Workspaces come from your tenant**, as a numbered list. Pick by number or by part of a name.
- **Unusable workspaces are listed too**, with the reason: no Fabric capacity, Premium Per User, or a paused capacity.
- **Running it again repairs the install.** It updates items in place and keeps your labels.

Command line equivalent: `agent-ops init`. Step by step: [Getting Started](./getting-started.md#run-the-setup).

## Active agents: your MAA, where, doing what

![The Active agents tab: Monthly Active Agents and five other cards, a trend of active agents, a table of surfaces and actions, and agents by workspace](images/app-active-agents.png)

The first tab opens with **Monthly Active Agents (MAA)**: the different agents that were active in the last 30 days. Everything on this tab counts agents, not events.

| Part | Shows |
|---|---|
| **Monthly Active Agents** | Your MAA: agents active in the 30 days ending on the last complete day |
| Weekly and Daily Active Agents | The same count over 7 days and 1 day |
| Agents per Person | Active agents divided by the people who own them |
| Active Principals | Non-human identities that were active, reviewed or not |
| Unreviewed Identities | Active identities that nobody has labelled |
| Active agents over time | A trend you can switch between day, week and month |
| Agents by surface and action | What they touched, and whether they looked, built, ran or wrote data |
| Agents by workspace | How many agents worked in each workspace |
| Unmapped activities | Activity names Agent Ops does not recognise yet. Shown only when there are any |

One agent can appear in several rows and columns, so these counts do not add up.

Command line equivalent: `agent-ops metrics --by surface,action,workspace --period day,week,month`.

## Total usage: everything agents did

![The Total usage tab: events over time stacked by workload, with tables and bars by action, agent, workspace and item](images/app-total-usage.png)

MAA tells you how many agents were active. This tab tells you how much they did: it counts events, across every agent.

- **Cards**: events, active agents, active days, workspaces touched and items touched.
- **Events over time, by workload**: one column per day, week or month. Each workload keeps its colour.
- **What they did in each workload**: events by action, with each workload's share and active days.
- **Events by agent**: select an agent to open its detail.
- **Events by workspace** and the **top 15 items**.

Choose **7 days**, **30 days** or **All loaded**, and group by day, week or month. Events add up, so each full split has the same total.

Command line equivalent: `agent-ops metrics --by agent,workspace,item --period day`.

## Agent detail: one agent at a time

![The Agent detail tab: one agent picked from a list, with its owner, tool, events over time and the items it touched](images/app-agent-detail.png)

Pick an agent from the list to see the same charts and tables for that agent alone. The line under the list shows its tool, its owner, and when it was first and last seen. The dates and grouping you chose on **Total usage** carry over.

If the agent is labelled Mixed, the tab says so and advises giving the agent its own identity.

Command line equivalent: `agent-ops metrics --agent "Contoso Sales Agent" --by surface,item --period day`.

## Review identities: decide what counts towards MAA

![The Review identities tab: an identity with its suggested label and evidence, next to the form to label it](images/app-review-identities.png)

Only identities you label Agent or Mixed count in MAA. Every non-human identity in the log gets a card. Unlabelled ones come first, busiest at the top.

- **Suggestion**: a label and the reason for it. Suggestions come from [fixed rules](./how-it-works.md#suggested-labels), and a person decides. The only label Agent Ops sets itself is Automation, for its own daily load.
- **Evidence**: the type of identity, its events in 30 days, what it touched, and in which workspaces.
- **Form**: label, name, owner and tool.
- **Merge or split**: say that two IDs are the same agent, or separate an ID that was joined by mistake. Agent Ops proposes a match when two unnamed service principals work in the same workspaces in the same hours. Manual merges and splits are listed at the bottom of the tab, each with **Undo**.

**Save and refresh** stores your labels and starts the pipeline. The page waits for it and then updates the numbers, which takes a few minutes. A merge or a split is saved as soon as you press its button, and shows in the numbers after the next refresh.

Command line equivalent: `agent-ops candidates`, `verify`, `merge` or `split`, then `refresh`.

## Power BI report: the same numbers as a report

`AgentOps_Report` is always installed, with or without the app. Its pages match the tabs:

| Tab in the app | Page in the report |
|---|---|
| Active agents | Monthly active agents |
| Total usage | Total agent usage |
| Agent detail | Agent detail |
| Review identities | Identities to review |

The report is read-only. To label identities, use the app or the command line. The usage and agent pages cover the last 30 loaded days.

## Semantic model: build your own

`AgentOps_SM` holds every measure, and the app, the report and the command line all read it. You can build your own reports on it. See [what each measure means](./how-it-works.md#what-the-numbers-mean).

## Command line: scripts and agents

Every command except `setup` accepts `--json`, which puts the result on stdout and progress on stderr. Commands never ask questions with `--json`. A coding agent can read [AGENTS.md](../AGENTS.md) for the one-page reference.

`agent-ops doctor` checks the sign-in, the activity log, Microsoft Graph, the workspace, its capacity, the items, the registry and the last pipeline run. Each problem comes with its fix.

## What it does not do

- It does not call an AI model.
- It does not show cost, capacity units or token usage.
- It does not send alerts.
- It does not show what people do in Fabric.
