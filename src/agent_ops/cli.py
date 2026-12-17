"""Command line entry point. Results go to stdout, progress to stderr."""

import argparse
import json
import sys

from .registry import LABELS


class AgentOpsError(Exception):
    pass


def open_app(args):
    from .app import AgentOps

    return AgentOps(args.workspace, args.auth, log=lambda m: print(f"  {m}", file=sys.stderr, flush=True))


def names(text):
    return [n.strip() for n in text.split(",") if n.strip()]


def build_parser():
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="print the result as JSON")
    shared.add_argument("--workspace", default=argparse.SUPPRESS,
                        help="workspace name or ID; remembered after init in .agent-ops/state.json")
    shared.add_argument("--auth", choices=("browser", "service-principal", "azure-cli"), default=argparse.SUPPRESS)
    parser = argparse.ArgumentParser(prog="agent-ops", parents=[shared],
                                     description="Monthly active agents for your own Microsoft Fabric tenant.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    def add(name, text):
        return commands.add_parser(name, help=text, description=text, parents=[shared])

    add("setup", "Start here: asks how to sign in and which workspace to use, then installs")
    p = add("init", "Create or repair every item, load the available history, print the link")
    p.add_argument("--time-zone", help="IANA name used to decide what a day is, e.g. America/New_York (default UTC)")
    p.add_argument("--retention-days", type=int, help="days of raw events to keep (default 90)")
    p.add_argument("--no-run", action="store_true", help="create the items without running the pipeline")
    p.add_argument("--no-app", action="store_true", help="skip the Fabric app; the report shows the same numbers")
    add("doctor", "Check permissions and item health, and say what to fix")
    p = add("refresh", "Run the pipeline now")
    p.add_argument("--days", type=int, default=2, help="days before today to pull again (default 2)")
    p = add("candidates", "List identities that nobody has reviewed, with evidence and a suggested label")
    p.add_argument("--all", action="store_true", help="include reviewed identities")
    p = add("verify", "Label one identity")
    p.add_argument("principal", help="key, alias, agent name, or an unambiguous start of one")
    p.add_argument("--label", required=True, choices=LABELS, help="Mixed counts as an agent and keeps the split advice")
    p.add_argument("--name", help="friendly name")
    p.add_argument("--owner", help="UPN of the person responsible")
    p.add_argument("--tool", help="what runs it, e.g. Claude Code")
    p = add("merge", "Treat an alias as part of another identity")
    p.add_argument("alias")
    p.add_argument("principal")
    p = add("split", "Make an alias its own identity")
    p.add_argument("alias")
    p = add("metrics", "Print the numbers the dashboard shows")
    p.add_argument("--by", type=names, default=[], help="surface, action, workspace, agent, item (comma separated)")
    p.add_argument("--period", type=names, default=[], help="day, week, month (comma separated)")
    p.add_argument("--agent", help="only this identity: a key, an alias, a name, or the start of one")
    p = add("uninstall", "Remove every item init created, including the registry")
    p.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    return parser


def run(app, args):
    c = args.command
    if c == "init":
        return app.init(args.time_zone, args.retention_days, backfill=not args.no_run, app=not args.no_app)
    if c == "doctor":
        return app.doctor()
    if c == "refresh":
        return app.refresh(args.days)
    if c == "candidates":
        return app.candidates(args.all)
    if c == "verify":
        return app.verify(args.principal, label=args.label, name=args.name, owner=args.owner, tool=args.tool)
    if c == "merge":
        return app.merge(args.alias, args.principal)
    if c == "split":
        return app.split(args.alias)
    if c == "metrics":
        return app.metrics(args.by, args.period, args.agent)
    if c == "uninstall":
        if not args.yes:
            if args.json or not sys.stdin.isatty():
                raise AgentOpsError("uninstall deletes the registry and all loaded history. Add --yes to confirm.")
            if input("Delete every Agent Ops item, including the registry? Type yes: ").strip() != "yes":
                raise AgentOpsError("Nothing was removed")
        return app.uninstall()


def show(command, result):
    if command == "doctor":
        for c in result["checks"]:
            print(f"{c['status'].upper():<5} {c['check']}: {c['detail']}")
            if c["fix"]:
                print(f"      Fix: {c['fix']}")
    elif command == "candidates":
        if not result:
            print("Nothing to review.")
        for r in result:
            e = r["evidence"] or {}
            print(f"{e.get('display_name') or r['principal_key']}  [{r['label'] or 'unreviewed'}]")
            print(f"  key        {r['principal_key']}")
            print(f"  suggested  {r['suggested_label']}: {r['suggested_reason']}")
            if e:
                print(f"  activity   {e['events_30d']} events in 30 days, {e['first_seen'][:10]} to {e['last_seen'][:10]}")
                print(f"  touched    {', '.join(e['surfaces'])} ({', '.join(e['actions'])}) in {', '.join(e['workspaces'])}")
                if len(e["aliases"]) > 1:
                    print(f"  aliases    {', '.join(e['aliases'])}")
                if e["possible_merges"]:
                    print(f"  same as?   {', '.join(e['possible_merges'])}")
            print()
    elif command == "metrics":
        for name, value in result["headline"].items():
            print(f"{name:<24}{str(value)[:10] if name == 'Last Loaded Day' else value}")
        for name, rows in {**result["slices"], **result["trend"]}.items():
            print(f"\nBy {name}")
            if rows:
                print(" " * 42 + "".join(f"{m:>15}" for m in ("Active Agents", "Agent Events")))
            for row in rows:
                first, *_ = row.values()
                rest = (row["Active Agents"], row["Agent Events"])
                label = str(first)[:10] if name in result["trend"] else str(first)
                print(f"  {label:<40}" + "".join(f"{0 if v is None else v:>15,}" for v in rest))
    else:
        for key, value in result.items():
            print(f"{key}: {json.dumps(value) if isinstance(value, (dict, list)) else value}")
        if command in ("verify", "merge", "split"):
            print("Run agent-ops refresh to update the numbers.")


def main(argv=None):
    args = build_parser().parse_args(argv)
    for name, default in (("json", False), ("workspace", None), ("auth", None)):
        setattr(args, name, getattr(args, name, default))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    from .app import ERRORS
    from .registry import UnknownPrincipal

    try:
        if args.command == "setup":
            if args.json or not sys.stdin.isatty():
                raise AgentOpsError("setup asks questions, so it needs a terminal. "
                                    "Without one, use agent-ops init --workspace <name or id>.")
            from . import wizard

            return wizard.run(args.auth)
        result = run(open_app(args), args)
    except (AgentOpsError, UnknownPrincipal, *ERRORS) as e:
        print(json.dumps({"error": str(e)}) if args.json else f"Error: {e}", file=sys.stdout if args.json else sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Run agent-ops setup or the same command again to carry on; it never creates duplicates.",
              file=sys.stderr)
        return 130
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        show(args.command, result)
    return 1 if args.command == "doctor" and not result["ok"] else 0


if __name__ == "__main__":
    sys.exit(main())
