# Agent Ops for Fabric

An installer that builds a "monthly active agents" app inside your own Microsoft Fabric workspace.

One command creates a lakehouse, two notebooks, a pipeline, a small database, a semantic model and a Fabric app. The pipeline loads your tenant's Fabric activity log every day. The app proposes which identities look like AI agents, asks you to verify them, and then shows how many unique agents were active per day, week and month, split by what they touched, what they did, and in which workspace.

Your data stays in your tenant. Nothing is hosted elsewhere.

## Status

Design only. No code yet.

- Design spec: [`docs/superpowers/specs/2026-12-16-agent-ops-design.md`](docs/superpowers/specs/2026-12-16-agent-ops-design.md)
- Sample data: [`tests/fixtures/`](tests/fixtures/)

## Planned commands

```
agent-ops init --workspace <name or id>
agent-ops doctor
agent-ops candidates
agent-ops verify <principal> --label Agent --name "..." --owner <upn> --tool "..."
agent-ops metrics --by surface,action,workspace --period day,week,month
```

See the spec for the full list and behaviour.
