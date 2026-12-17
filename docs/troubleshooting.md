# Troubleshooting

Start with `agent-ops doctor`. It checks the sign-in, the permissions, the items and the last run, and prints a fix for each problem it finds.

## Installation

### Problem: "Agent Ops needs Python 3.11 or later"

**Cause**: `python` starts an older version.

**Solution**: Install a newer one from <https://www.python.org/downloads/> and run `install.py` with it. On Windows, `py -3.12 install.py` picks a version. On macOS and Linux the command may be `python3`.

### Problem: "Python could not create the environment"

**Cause**: On Debian and Ubuntu, the `venv` part of Python is a separate package.

**Solution**: `sudo apt install python3-venv`, then run `install.py` again.

### Problem: `agent-ops` is not recognised as a command

**Cause**: `install.py` puts it in `.venv`, which is not on your PATH.

**Solution**: Use the full path or activate the environment: see [Run commands later](./getting-started.md#run-commands-later).

### Problem: "Nothing is installed from this folder"

**Cause**: You are in another folder, or `.agent-ops` was deleted. That folder remembers the workspace.

**Solution**: Go to the folder you installed from, or add `--workspace "<name or id>"`.

### Problem: "Waiting for Fabric to release the name"

**Cause**: Fabric keeps the name of a deleted item for some minutes, which a reinstall runs into.

**Solution**: Nothing to do. The installer keeps trying for up to 15 minutes.

## Sign-in and permissions

### Problem: "This identity cannot read the Fabric activity log"

**Cause**: The account is not a Fabric administrator, or the service principal is not allowed to use the admin APIs.

**Solution**: For a person, ask for the Fabric administrator role, or have an administrator run the setup. For a service principal, add it to a security group and allow that group in the Fabric admin portal, under **Tenant settings > Admin API settings > Service principals can access read-only admin APIs**. Such a change can take a while to apply.

### Problem: The browser signs in to the wrong tenant

**Cause**: You are a guest in the tenant you want to measure, and the sign-in uses your home tenant.

**Solution**: Set `AGENT_OPS_TENANT_ID` to the other tenant's ID. If this folder already remembers an account, delete `.agent-ops/account.json`. Then start again.

### Problem: "Service principal sign-in needs ..."

**Cause**: One or more of the three variables is not set in this terminal.

**Solution**: Set the ones it names. See [Environment variables](./configuration.md#environment-variables).

### Problem: Identities show as long IDs instead of names

**Cause**: The account that ran the install cannot read Microsoft Graph, so names cannot be looked up. Identities that first appear in a daily run also have no name yet.

**Solution**: Grant `Application.Read.All` with admin consent, then run `agent-ops refresh`. Or type a name yourself in **Review identities**.

## Choosing a workspace

### Problem: My workspace is not in the list

**Cause**: You are only a Viewer there, or it is a personal workspace.

**Solution**: Ask for the Contributor role or higher, then start the setup again.

### Problem: My workspace is under "These cannot be used"

| Reason shown | What to do |
|---|---|
| no Fabric capacity | Assign a Fabric capacity (F, P or trial) in the workspace settings |
| Premium Per User, which cannot hold Fabric items | Assign a Fabric capacity instead |
| its capacity (...) cannot hold Fabric items | Assign a Fabric capacity instead |
| its capacity is paused | Resume the capacity |

## The app

### Problem: The app was not deployed, and the link opens the report

**Cause**: Node.js is missing or older than version 22, the app's own sign-in did not finish, or the deployment was refused. The message says which.

**Solution**: Fix what the message names and run the setup again. The deployment tool's full output is in `.agent-ops/app-deploy.log`. If Fabric refuses the app, ask your administrator whether Fabric Apps (preview) is turned on for the tenant. The report covers the same numbers in the meantime.

### Problem: "The semantic model did not answer" or "The registry did not answer"

**Cause**: Usually the signed-in person has no access to `AgentOps_SM` or `AgentOps_DB`, or the capacity is paused or overloaded. The rest of the message says more.

**Solution**: Give them access to the app, the semantic model and the database, and check the capacity.

### Problem: Save and refresh says the pipeline run failed

**Cause**: Your labels are saved. Only the run that updates the numbers failed.

**Solution**: Open `AgentOps_Daily_PL` in Fabric to see the error, then run `agent-ops refresh`.

## The numbers

### Problem: MAA and every other agent number is zero

**Cause**: Nothing is labelled Agent or Mixed yet, or the numbers have not been refreshed since you labelled something.

**Solution**: Label an identity, then press **Save and refresh** or run `agent-ops refresh`.

### Problem: An agent I know about is missing

**Cause**: It uses a person's sign-in with a client Agent Ops does not recognise, so it looks like that person. Or it has done nothing that Fabric logs.

**Solution**: Give the agent its own service principal. Its activity from then on is counted once you label it.

### Problem: Today's activity is missing

**Cause**: The cards end on the last complete day. The log itself can also lag.

**Solution**: Wait for the next day. The daily run loads the last few days again, so late events are picked up.

### Problem: The numbers stopped moving

**Cause**: The daily run is failing. It runs as the account that installed Agent Ops, so check whether that account still exists and still has its permissions.

**Solution**: Run `agent-ops doctor` and look at "Last pipeline run". If the account is the problem, see "Who does the daily run use?" in the [FAQ](./faq.md).

### Problem: The app or the report is slow

**Cause**: Fabric delays queries when a capacity is overloaded. Other work on the same capacity counts too.

**Solution**: Check the capacity's load in the Microsoft Fabric Capacity Metrics app, and avoid running several refreshes in a row.

Still stuck? [Open an issue](https://github.com/pugliabi/fabric-agent-ops/issues) with the output of `agent-ops doctor`. Remove names and IDs first, because issues are public.
