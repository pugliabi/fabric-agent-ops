# AGENTS.md

Guidance for coding agents working in this repository.

## Start here

Read `docs/superpowers/specs/2026-12-16-agent-ops-design.md` before writing anything. It is the source of truth for behaviour, names and scope. If the spec and this file disagree, the spec wins.

## Rules

- **Write for a public repository.** Anyone can read what is committed here, history included.
- **Never commit secrets.** No client secrets, tokens, tenant-specific IDs or real user names in code, notebooks, fixtures or commit messages. Credentials come from environment variables or Azure Key Vault (spec section 10).
- **No LLM calls in version 1.** The suggestion engine is rules only (spec section 7).
- **Fixtures are anonymised.** If you add events to `tests/fixtures/`, replace GUIDs, user names, workspace names and item names first, and drop `ClientIP`.
- **`core/` stays dependency-free.** `src/agent_ops/core/identity.py` and `classify.py` use the standard library only, because the installer embeds them into a Fabric notebook.
- **Item names are fixed.** Use the names in spec section 4 exactly.

## Build order

Follow the milestones in spec section 16, in order. Each one must work on its own before the next starts. Milestone 1 (core logic plus unit tests against the fixture) needs no Fabric access.

## Before calling something done

Run the tests, and for anything that touches Fabric, run the install smoke test in spec section 15 against a scratch workspace. Report what you ran and what it returned.

## Command reference

Every command except `setup` accepts `--json` (result on stdout, progress on stderr), `--workspace` and `--auth browser|service-principal|azure-cli`. After `init`, the workspace and sign-in method are remembered in `.agent-ops/state.json` in the current folder. Failures exit 1 and, with `--json`, print `{"error": "..."}`.

For unattended use, set `AGENT_OPS_TENANT_ID`, `AGENT_OPS_CLIENT_ID` and `AGENT_OPS_CLIENT_SECRET`, or `AGENT_OPS_AUTH=azure-cli`.

| Command | Does |
|---|---|
| `setup` | The guided install for a person at a terminal. It asks questions, so agents use `init` |
| `init --workspace <name or id> [--time-zone <IANA>] [--retention-days N] [--no-app] [--no-run]` | Creates or repairs every item, loads the history, prints the link. Safe to repeat |
| `doctor` | Checks permissions and item health. Each problem comes with its fix |
| `refresh [--days N]` | Runs the pipeline now and waits for it (2 to 4 minutes) |
| `candidates [--all]` | Unreviewed identities with evidence and a suggested label |
| `verify <principal> --label Agent\|Automation\|Human\|Ignore\|Mixed [--name] [--owner] [--tool]` | Labels one identity. `<principal>` is a key, an alias, a name, or an unambiguous start of one |
| `merge <alias> <principal>` / `split <alias>` | Joins an alias to another identity, or makes it stand alone |
| `metrics [--by surface,action,workspace,agent,item] [--period day,week,month] [--agent <principal>]` | The dashboard's numbers, read from `AgentOps_SM`. `--agent` limits everything to one identity. `item` lists the top 20 |
| `uninstall --yes` | Deletes every item `init` created, including the registry and all history |

`verify`, `merge` and `split` change the numbers only after the next `refresh`. Do not label identities on a person's behalf: ask who they are first.
