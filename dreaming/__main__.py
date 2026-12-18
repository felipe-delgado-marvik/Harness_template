"""CLI: uv run python -m dreaming [--dry-run]   (schedule it nightly with cron)."""
import argparse

from dreaming.run import dream
from harness.config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(prog="dreaming")
    parser.add_argument("--config", default="config/harness.yaml")
    parser.add_argument("--dry-run", action="store_true", help="list pending transcripts and lint; call no model")
    parser.add_argument("--batch-size", type=int, default=20)
    args = parser.parse_args()
    r = dream(load_config(args.config), batch_size=args.batch_size, dry_run=args.dry_run)
    print(f"analyzed: {r.analyzed}  pending: {r.pending}  cost: ${r.cost_usd:.4f}  run: {r.run_dir}")
    print("lint before:\n" + r.lint_before.to_text())
    print("lint after:\n" + r.lint_after.to_text())


if __name__ == "__main__":
    main()
