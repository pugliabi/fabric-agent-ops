# Configuration Reference

Most people need none of this: the [guided setup](./getting-started.md#run-the-setup) asks for what matters. This page lists every option, environment variable, saved setting and map.

## Options for every command

| Option | What it does |
|---|---|
| `--json` | Prints the result as JSON on stdout, and progress on stderr |
| `--workspace <name or id>` | The workspace to use. After an install, the folder remembers it. `setup` ignores this and shows its list |
| `--auth browser\|azure-cli\|service-principal` | How to sign in. After an install, the folder remembers this too |

They work before or after the command name.

## Commands

### agent-ops setup

The guided install. `python install.py` starts it, and passes on any options you add. It needs a terminal, and refuses to run with `--json`.

### agent-ops init

Creates or repairs every item, loads history, and prints a link. Safe to repeat.

| Option | Default | What it does |
|---|---|---|
| `--time-zone <name>` | The current setting, else UTC | IANA name that decides when a day starts and ends, such as `America/New_York` |
| `--retention-days <n>` | The current setting, else 90 | How many days of raw events to keep. Days that are removed also leave the numbers |
| `--no-run` | Off | Creates the items without running the pipeline |
| `--no-app` | Off | Skips the Fabric app |

The first run loads the available history. Later runs load today and the two days before it.

### agent-ops doctor

Checks permissions and item health. No options of its own. Exits with code 1 if a check fails.

### agent-ops refresh

Runs the pipeline now and waits for it.

| Option | Default | What it does |
|---|---|---|
| `--days <n>` | 2 | How many days before today to load again. Fabric keeps 27 |

### agent-ops candidates

Lists identities nobody has reviewed. `--all` includes the reviewed ones.

### agent-ops verify

Labels one identity: `agent-ops verify <principal> --label <label>`. `<principal>` is a key, an alias, a name, or the start of one if it matches only one identity.

| Option | What it does |
|---|---|
| `--label Agent\|Automation\|Human\|Ignore\|Mixed` | Required. See [Which label to choose](./getting-started.md#which-label-to-choose) |
| `--name <text>` | What people call it |
| `--owner <sign-in name>` | The person responsible |
| `--tool <text>` | What runs it, such as Claude Code |

### agent-ops merge and agent-ops split

`agent-ops merge <alias> <principal>` makes an ID part of another identity. `agent-ops split <alias>` makes it stand alone.

### agent-ops metrics

Prints [Monthly Active Agents (MAA)](./monthly-active-agents.md) and the other headline numbers.

| Option | What it does |
|---|---|
| `--by <list>` | Any of `surface`, `action`, `workspace`, `agent`, `item`, separated by commas. `item` lists the top 20 |
| `--period <list>` | Any of `day`, `week`, `month`, separated by commas |
| `--agent <principal>` | Limits everything to one identity |

### agent-ops uninstall

Deletes every item Agent Ops created, including your labels and all loaded history. Asks first. `--yes` skips the question, and is required with `--json` or without a terminal.

## Environment variables

| Variable | What it does |
|---|---|
| `AGENT_OPS_AUTH` | `browser`, `azure-cli` or `service-principal`. Used when `--auth` is not given |
| `AGENT_OPS_TENANT_ID` | The tenant to sign in to. Set it for a service principal, or for a browser sign-in if you are a guest in the tenant you want to measure |
| `AGENT_OPS_CLIENT_ID` | The service principal's application ID |
| `AGENT_OPS_CLIENT_SECRET` | The service principal's secret. Agent Ops reads it and never saves it |

The sign-in method is chosen in this order: `--auth`, then `AGENT_OPS_AUTH`, then the one this folder remembers, then a service principal if all three of its variables are set, then the browser.

## Files on your computer

All of them are in the folder you installed from, and git ignores them.

| Path | What's in it |
|---|---|
| `.venv/` | The private Python environment that `install.py` creates |
| `.agent-ops/state.json` | Your workspace, the IDs of the items, and how you sign in |
| `.agent-ops/account.json` | Which account signed in through the browser. Names and IDs only, no password or token |
| `.agent-ops/app/` | The working copy that the app is deployed from |
| `.agent-ops/app-deploy.log` | What the deployment tool printed last time |

If you delete `.agent-ops`, pass `--workspace` once and Agent Ops finds its items again by name.

## Settings in the workspace

These are rows in the table `dbo.app_settings` in `AgentOps_DB`.

| Key | What it is |
|---|---|
| `time_zone` | Set with `--time-zone` or in the setup. Takes effect on the next run |
| `retention_days` | Set with `--retention-days` |
| `loader_principals`, `installed_items`, `workspace_id`, `backfilled` | Written by the installer. Leave them alone |

### Load with a service principal from Key Vault

The daily load normally uses the token of the account that runs the pipeline, so no secret is stored. If that account cannot read the activity log, the load can use a service principal whose secret is in Azure Key Vault. Add these rows to `dbo.app_settings` yourself:

| Key | Value |
|---|---|
| `key_vault_url` | The vault's address |
| `key_vault_secret` | The name of the secret, not the secret itself |
| `loader_tenant_id` | The tenant ID |
| `loader_client_id` | The service principal's application ID |

The account that runs the pipeline must be allowed to read that secret. This path has not been tested on a live tenant yet.

## Schedule

The pipeline `AgentOps_Daily_PL` runs every day at 06:00 UTC. Change the time in Fabric, in the pipeline's schedule settings. Running the setup again leaves an existing schedule alone.

## Maps

Three CSV files in [`maps/`](../maps) decide how events are classified. They are copied into the notebooks at install time, so run the setup again after a change.

| File | Turns | Into |
|---|---|---|
| `activity_map.csv` | An activity name | An action, and sometimes a surface |
| `surface_map.csv` | An object type | A surface, such as Semantic model or Lakehouse |
| `user_agent_map.csv` | The client name an event carries | A client family, such as Power Automate flow |

In `activity_map.csv`, `match` is `exact` or `prefix`. An exact row wins, then the first matching prefix. `action` is one of Looked, Built, Ran, Wrote data or Excluded, and excluded activities are left out of every number. Leave `surface` empty to use the object type. `via_mcp` is `1` for activity through the Power BI MCP server.
