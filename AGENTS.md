# AGENTS.md

Guidance for coding agents working in this repository.

## Start here

Read `docs/superpowers/specs/2026-12-16-agent-ops-design.md` before writing anything. It is the source of truth for behaviour, names and scope. If the spec and this file disagree, the spec wins.

## Rules

- **Keep this repository private.** It is a gift that has not been given yet. Do not publish it, open public issues, or post about it.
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

To be written as the CLI is built (spec section 11). Keep it to one page.
