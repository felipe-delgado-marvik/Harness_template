"""CLI: uv run python -m dreaming [--dry-run]   (schedule it nightly with cron)."""
import argparse

from dreaming.run import dream
from harness.config import load_config
from harness.principal import Principal


def main() -> None:
    parser = argparse.ArgumentParser(prog="dreaming")
    parser.add_argument("--config", default="config/harness.yaml")
    parser.add_argument("--dry-run", action="store_true", help="list pending transcripts and lint; call no model")
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--org", default=None, help="only this org (default: every org)")
    parser.add_argument("--user", default=None, help="dream for one user only (default: every user with runs)")
    args = parser.parse_args()
    principal = Principal(args.org, args.user) if args.user else None
    r = dream(load_config(args.config), principal=principal, org=args.org, batch_size=args.batch_size,
              dry_run=args.dry_run)
    print(f"total analyzed: {r.analyzed}  pending: {r.pending}  cost: ${r.cost_usd:.4f}")
    for who, pr in r.per_principal.items():
        print(f"\n[{who}] analyzed: {pr.analyzed}  pending: {pr.pending}  run: {pr.run_dir}")
        print("lint after:\n" + pr.lint_after.to_text())


if __name__ == "__main__":
    main()
