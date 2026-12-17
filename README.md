<p align="center">
  <img src="docs/images/agent-ops-banner.png" alt="Agent Ops for Fabric: monthly active agents for your own Microsoft Fabric tenant" width="100%">
</p>

# Agent Ops for Fabric

See which AI agents are active in your Microsoft Fabric tenant, and what they work on.

<p align="center">
  <a href="docs/video/agent-ops-tour.mp4"><img src="docs/images/agent-ops-tour.gif" alt="Preview of the Agent Ops tour video. Select it to open the full video." width="100%"></a>
</p>
<p align="center"><a href="docs/video/agent-ops-tour.mp4"><strong>Watch the full video</strong></a> (91 seconds, captions, no sound): what Agent Ops is, how to install it, and what each tab shows.</p>

Every name and number in the pictures and the video is invented sample data.

A guided setup builds everything inside a Fabric workspace you choose: a lakehouse, two notebooks, a daily pipeline, a small database, a semantic model, a Power BI report and a Fabric app. The pipeline loads your tenant's activity log. Agent Ops suggests which identities look like agents, a person confirms them, and the app then shows how many were active per day, week and month and what they did.

Your data stays in your tenant. Nothing is hosted elsewhere, and no AI model is called: the suggestions are fixed rules.

## Quickstart

You need:

- **Python 3.11 or later**
- **A workspace on a Fabric capacity** (F, P or trial) where you can create items
- **Permission to read the tenant's activity log**: a Fabric administrator, or a service principal allowed by the tenant setting "Service principals can access read-only admin APIs"
- **Node.js 22 or later** for the app. Without it you get the Power BI report

```
git clone https://github.com/pugliabi/fabric-agent-ops.git
cd fabric-agent-ops
python install.py
```

No git? Use **Code > Download ZIP** on GitHub, unzip it, and run `python install.py` in that folder.

The setup asks its questions first. After that the install takes about five minutes and needs nothing from you. Run `python install.py` again at any time to repair or update it: it does not create duplicates, and it keeps your labels. Full walkthrough in [Getting Started](docs/getting-started.md).

**Then label your agents.** Nothing counts as an agent until a person has labelled it, so the numbers start at zero.

## A tour of what you can do

### Set it up by answering a few questions

![The guided setup in a terminal, showing the sign-in choices and the numbered list of workspaces](docs/images/setup-terminal.png)

`install.py` checks your computer, signs you in, checks that you may read the activity log, and lists the workspaces that can hold Fabric items. Workspaces that cannot are listed with the reason. Nothing is created in Fabric until you have seen a summary and said yes.

It answers: *which of my workspaces can I put this in?*

### See how many agents are active

![The Active agents tab: headline cards, a trend of active agents, a table of surfaces and actions, and agents by workspace](docs/images/app-active-agents.png)

**Active agents** opens with cards for the last 1, 7 and 30 days. Below them are a trend by day, week or month, a table of what agents touched and what they did to it, and the number of agents in each workspace.

It answers: *how many agents did we have this month, and in which workspaces?*

### See everything they did

![The Total usage tab: events over time stacked by workload, with tables and bars by action, agent, workspace and item](docs/images/app-total-usage.png)

**Total usage** adds up the work of every agent. A stacked chart shows events over time by workload, and the panels below split them by action, agent, workspace and item. Switch between 7 days, 30 days and everything loaded, and select an agent's bar to open its detail.

It answers: *which parts of Fabric do our agents use most, and which agent is the busiest?*

### Follow one agent

![The Agent detail tab: one agent picked from a list, with its owner, tool, events over time and the items it touched](docs/images/app-agent-detail.png)

**Agent detail** shows the same view for the one agent you pick, with its tool, its owner, and when it was first and last seen. Use it to check what an agent worked on, in which workspaces, and on which days.

It answers: *what did this agent touch last week?*

### Decide what counts as an agent

![The Review identities tab: an identity with its suggested label and evidence, next to the form to label it](docs/images/app-review-identities.png)

**Review identities** lists every non-human identity found in the log, with a suggested label, the reason for it, and the evidence. Choose a label, add a name, an owner and a tool, and press **Save and refresh**. If one agent shows up under two IDs you can merge them, and you can split them again later.

It answers: *what is this service principal, and does it behave like an agent or like a schedule?*

Every tab in more detail: [Features](docs/features.md).

## The `agent-ops` command line

The same work from a terminal, for people, scripts and agents. Every command except `setup` accepts `--json`.

| Command | What it does |
|---|---|
| `agent-ops setup` | The guided install that `install.py` starts |
| `agent-ops init --workspace "<name or id>"` | The same install without questions |
| `agent-ops doctor` | Checks permissions and item health, and says what to fix |
| `agent-ops refresh` | Runs the pipeline now |
| `agent-ops candidates` | Lists identities nobody has reviewed, with evidence and a suggested label |
| `agent-ops verify <key> --label Agent` | Labels one identity |
| `agent-ops merge <alias> <key>` / `agent-ops split <alias>` | Joins two identities, or separates them |
| `agent-ops metrics` | Prints the numbers the dashboard shows |
| `agent-ops uninstall` | Deletes every item it created, including your labels, after asking |

`install.py` puts the command in a private Python environment, so type `.venv\Scripts\agent-ops` on Windows or `.venv/bin/agent-ops` elsewhere. Run it from the folder you installed from. Recipes are in [Examples](docs/examples.md), and every option is in [Configuration](docs/configuration.md).

## How the numbers work

![How Agent Ops works: the activity log goes through two notebooks into a lakehouse and a semantic model, which feeds the app and the report. Labels come from a database](docs/images/how-it-works.png)

- **Active** means at least one event in the activity log.
- **Daily, weekly and monthly** cards cover 1, 7 and 30 days, ending on the last complete day in your time zone.
- **One agent counts once** in a total, even if it appears in several places. The slices of agent counts do not add up, on purpose.
- **Usage** counts events, so its slices do add up. One task can log many events: writing a table to a lakehouse logs one for each file.
- **Mixed** is one identity that both follows a schedule and works like an agent. It counts as an agent, and the advice is to give the agent its own identity.

The rules behind this are in [How It Works](docs/how-it-works.md).

### What it cannot see

- An agent that uses a person's own sign-in and sends no client name looks like that person. Give each agent its own identity.
- Two tools sharing one service principal are one identity.
- Interactive activity by people is kept only in the raw table, for 90 days unless you change it. It is never classified or shown.

### Who can do what

The daily pipeline runs as whoever installed it, so use an account that will stay. Opening the app requires access to the app, the semantic model and `AgentOps_DB`, and labels are saved under the signed-in person's own permissions. **Save and refresh** starts the pipeline as the app's owner.

## Repository layout

```
install.py            start here: creates .venv, installs the tool, starts the guided setup
src/agent_ops/        the command line and the installer (Python 3.11+)
src/agent_ops/core/   who did it and what they did: the logic that also runs in Fabric
maps/                 CSV files that turn activity names and object types into actions and surfaces
fabric_items/         the notebooks, pipeline, semantic model, report and database tables
app/                  the Fabric app (React, deployed with Rayfin)
tests/                unit tests with an anonymised sample of the activity log
docs/                 documentation
```

To work on it:

```
pip install -e .[dev]
pytest
cd app && npm ci && npx tsc --noEmit && npm test
```

The logic in `src/agent_ops/core/`, `src/agent_ops/candidates.py` and `maps/` is copied into the Fabric notebooks at install time, so the tests cover the code that runs there. Coding agents should read [AGENTS.md](AGENTS.md) first.

## Documentation

- [Getting Started](docs/getting-started.md): install it, label your first agent, check that it works
- [Features](docs/features.md): every tab, the report and the command line
- [Examples](docs/examples.md): recipes to copy
- [Configuration](docs/configuration.md): every option, setting and environment variable
- [How It Works](docs/how-it-works.md): from the activity log to the numbers
- [Troubleshooting](docs/troubleshooting.md): common problems and their fixes
- [FAQ](docs/faq.md): short answers

## Licence

[MIT](LICENSE)
