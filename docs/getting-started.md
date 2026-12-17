# Getting Started

This guide takes you from a downloaded folder to your first [Monthly Active Agents (MAA)](./monthly-active-agents.md) number. For the short version, see the [README quickstart](../README.md#quickstart).

## Prerequisites

- **Python 3.11 or later** to run the installer and the command line.
- **A workspace on a Fabric capacity** (F, P or trial) where you are an Admin, Member or Contributor. Pro and Premium Per User workspaces cannot hold Fabric items.
- **Permission to read the tenant's activity log.** Sign in as a Fabric administrator, or use a service principal in a security group allowed by the tenant setting "Service principals can access read-only admin APIs" (Fabric admin portal > Tenant settings > Admin API settings).
- **Node.js 22 or later** (optional), from <https://nodejs.org>. It is needed only to deploy the Fabric app. Without it you get the Power BI report, which covers the same numbers.
- **Microsoft Graph `Application.Read.All`** with admin consent (optional). It gives identities their names and joins their IDs automatically. Without it they show as IDs, and you merge them by hand.

## Download it

With git:

```
git clone https://github.com/pugliabi/fabric-agent-ops.git
cd fabric-agent-ops
```

Without git, use **Code > Download ZIP** on GitHub, unzip the file, and open a terminal in the unzipped folder.

## Run the setup

```
python install.py
```

This creates a private Python environment in `.venv`, installs the tool there, and starts the guided setup. Where there is a default it is shown in brackets: press Enter to accept it. Press Ctrl+C to stop.

![The guided setup in a terminal, showing the sign-in choices and the numbered list of workspaces](images/setup-terminal.png)

1. **Check this computer.** If Node.js is missing or too old, you can stop and install it, or continue without the app.
2. **Sign in.** Choose the browser, the Azure CLI, or a service principal. The setup shows which account it got and asks if it is the right one. Use an account that will stay: the daily load runs as this account.
3. **Check permission to read the activity log.** If the account is not allowed, the setup names the tenant setting to change and stops.
4. **Choose a workspace.** Type a number, or part of a name. Workspaces that cannot be used are listed below the others with the reason. If Agent Ops is already in the workspace you choose, the setup says so and will update it.
5. **Options.** Your time zone, which decides when a day starts and ends (a city name works), and whether to install the app as well as the report.
6. **Confirm.** A summary of the account, the workspace and what will be created. **Nothing is created in Fabric before you say yes here.**
7. **Install.** The tool that deploys the app has its own sign-in, which comes first. The rest takes about five minutes and asks nothing more.

When it finishes you get a link to the app, or to the report if the app was left out. The first run loads the history Fabric still has, about 28 days.

### Install without questions

For scripts and agents, the same install is one command:

```
pip install .
agent-ops init --workspace "Contoso Agent Ops" --time-zone America/New_York
```

See [Configuration](./configuration.md#agent-ops-init) for the options and for [unattended sign-in](./configuration.md#environment-variables).

## Label your first agent

MAA starts at zero, because nothing counts as an agent until a person has labelled it. Once you label one, it counts for all the history that was loaded.

### In the app

1. Open the link from the setup and go to **Review identities**.
2. Read the suggestion and the evidence for the first identity. If you do not know what it is, ask the person who owns it before you label it.
3. Choose a **Label**. Add a **Name**, an **Owner** and a **Tool** if you know them.
4. Press **Save and refresh**. Your labels are saved at once, and the numbers follow a few minutes later.

### In the terminal

```
agent-ops candidates
agent-ops verify <key> --label Agent --name "Contoso Sales Agent" --owner alex@example.com --tool "Claude Code"
agent-ops refresh
```

`<key>` is the value next to `key` in the list. The start of it is enough if it matches only one identity.

### Which label to choose

| Label | Use it for | Counts as an agent |
|---|---|---|
| Agent | Work that an AI agent decides on as it goes | Yes |
| Automation | Schedules, flows and scripts that do the same thing every time | No |
| Mixed | One identity that does both | Yes |
| Human | A person's own work | No |
| Ignore | Anything else you do not want to review again | No |

## Run commands later

`install.py` does not change your PATH. From the folder you installed from, type the full path:

| System | Command |
|---|---|
| Windows | `.venv\Scripts\agent-ops doctor` |
| macOS and Linux | `.venv/bin/agent-ops doctor` |

Or activate the environment once per terminal (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` elsewhere) and type `agent-ops`. The other examples in these docs assume you did.

Always use the same folder. It holds `.agent-ops`, which remembers your workspace and how you sign in.

## Verify everything works

1. `agent-ops doctor` prints OK for each check. A problem comes with its fix.
2. The **Active agents** tab names the last complete day under the cards.
3. After you label an agent and refresh, **Monthly Active Agents** is at least 1, if that agent was active in those 30 days. That is your first MAA.

## Update or remove it

**Update:** get the newer version into the same folder (`git pull`, or unzip over it) and run `python install.py` again.

**Remove:** `agent-ops uninstall` asks first, then deletes every item it created. This includes the database with your labels and all loaded history. It leaves the `.venv` and `.agent-ops` folders on your computer, which you can delete.

Something not working? See [Troubleshooting](./troubleshooting.md).
