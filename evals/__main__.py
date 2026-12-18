"""CLI: uv run python -m evals --split dev [--no-judge] [--unlock-test]"""
import argparse
import json
from dataclasses import asdict

from evals.run_eval import run_eval
from harness.config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(prog="evals")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--config", default="config/harness.yaml")
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--unlock-test", action="store_true", help="allow the locked test split (final check only)")
    args = parser.parse_args()
    s = run_eval(args.split, load_config(args.config), use_judge=not args.no_judge, unlock_test=args.unlock_test)
    print(json.dumps(asdict(s), indent=2, default=str))


if __name__ == "__main__":
    main()
