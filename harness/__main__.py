"""CLI.

  uv run python -m harness run "Write a brief on the sources in workspace/"
  uv run python -m harness chat --org acme --user alice [--session <id>]
  uv run python -m harness forget --org acme --user alice [--yes]
"""
import argparse
import json

from harness.config import load_config
from harness.principal import Principal


def _principal_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--org", default="default")
    p.add_argument("--user", default="default")


def main() -> None:
    parser = argparse.ArgumentParser(prog="harness")
    parser.add_argument("--config", default="config/harness.yaml")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="run one task session")
    run.add_argument("task")
    _principal_args(run)
    chat = sub.add_parser("chat", help="interactive chat (Ctrl-D to exit)")
    _principal_args(chat)
    chat.add_argument("--session", default=None, help="resume a session id")
    forget = sub.add_parser("forget", help="delete a principal's memory, sessions and runs")
    _principal_args(forget)
    forget.add_argument("--yes", action="store_true", help="actually delete (default: dry run)")
    args = parser.parse_args()
    cfg = load_config(args.config)
    principal = Principal(args.org, args.user)

    if args.cmd == "run":
        from harness.loop import run_session
        print(json.dumps(run_session(args.task, cfg, principal=principal).summary(), indent=2))
    elif args.cmd == "chat":
        from harness.chat import chat_turn
        session = args.session
        while True:
            try:
                message = input("you> ").strip()
            except EOFError:
                print(f"\nsession: {session}")
                return
            if not message:
                continue
            r = chat_turn(message, cfg, principal=principal, session_id=session)
            session = r.session_id
            print(f"agent> {r.reply}\n  [{r.status} · ${r.cost_usd:.4f} · session {session}]")
    elif args.cmd == "forget":
        from harness.lifecycle import forget as do_forget
        paths = do_forget(cfg, principal, dry_run=not args.yes)
        verb = "deleted" if args.yes else "would delete (pass --yes to delete)"
        print(f"{verb}:\n" + ("\n".join(f"  {p}" for p in paths) or "  nothing"))


if __name__ == "__main__":
    main()
