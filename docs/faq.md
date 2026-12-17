# FAQ

**What is MAA?**
Monthly Active Agents (MAA): the number of different AI agents that did something in your Fabric tenant in the last 30 days. It is the main number in Agent Ops. See [Monthly Active Agents](./monthly-active-agents.md).

**How is MAA different from MAU?**
Monthly active users (MAU) counts people. MAA counts agents, and leaves people out.

**Why is my MAA zero?**
Nothing is labelled Agent or Mixed yet, or the numbers have not been refreshed since. [Label your first agent](./getting-started.md#label-your-first-agent).

**Do I have to wait a month for a useful MAA?**
No. The first run loads about 28 days of history, and labels apply to all of it.

**What counts as an agent?**
An identity that a person has labelled Agent or Mixed. Those are the ones in MAA. Agent Ops suggests labels and does not decide. The one label it sets itself is Automation, for its own daily load.

**Does my data leave my tenant?**
No. Everything is stored in the workspace you choose. The tools call Microsoft's services, and download open-source packages during the install. Details: [Where your data goes](./how-it-works.md#where-your-data-goes).

**Does it use AI?**
No. The suggestions are fixed rules, listed in [How It Works](./how-it-works.md#suggested-labels).

**Can I see what people do with it?**
No tab or page shows it. Interactive activity by people is left out of every table except the raw copy of the log, so limit who can open the lakehouse.

**What does it cost?**
Agent Ops is free, under the MIT licence. The daily run, the database, the app and the report use the workspace's Fabric capacity. How much depends on how busy your tenant is.

**Do I have to be a Fabric administrator?**
To install it and load the log, yes, or use a service principal that is allowed to read the admin APIs. People who only look at the numbers do not.

**Do I need the app?**
No. The Power BI report covers the same numbers, and you can label identities from the command line.

**Who does the daily run use?**
The account that installed Agent Ops, so choose one that will stay. If that person leaves, have someone else run the setup on the same workspace. Then check in Fabric who owns the pipeline and its schedule, because the setup leaves an existing schedule alone.

**How far back does it go?**
Fabric keeps about 28 days, and the first run loads all of it. From then on Agent Ops builds its own history: 90 days, unless you change `--retention-days`.

**Why do the numbers by workspace not add up to the total?**
An agent that works in three workspaces counts once in each, and once in the total. Events do add up. See [What the numbers mean](./how-it-works.md#what-the-numbers-mean).

**Why does one agent have thousands of events?**
Fabric logs some work in small pieces. Writing one table to a lakehouse logs an event for each file. Compare active days as well as events.

**Claude Code and another tool use the same service principal. Can it tell them apart?**
No. The log shows one identity. Give each agent its own.

**What is the difference between Automation and Agent?**
Automation does the same thing every time, usually on a schedule. An agent decides what to do as it goes. Use Mixed if one identity does both, and consider splitting it into two.

**Is it safe to run the setup twice?**
Yes. It updates the items it finds, does not create duplicates, and keeps your labels.

**Can I install it in two workspaces?**
Yes. Use a separate folder for each, because a folder remembers one workspace. Each install loads the whole tenant's log, so one is usually enough.

**How do I remove it?**
`agent-ops uninstall`. It deletes your labels and all loaded history too, and asks first.

**Can an agent install it?**
Yes, with `agent-ops init`, which asks no questions of its own. Point it at [AGENTS.md](../AGENTS.md). Labelling should stay with a person who knows what the identity is.
