"""CLI: uv run python -m harness run "Write a brief on the sources in workspace/" """
import argparse
import json

from harness.config import load_config
from harness.loop import run_session


def main() -> None:
    parser = argparse.ArgumentParser(prog="harness")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="run one agent session")
    run.add_argument("task")
    run.add_argument("--config", default="config/harness.yaml")
    args = parser.parse_args()
    result = run_session(args.task, load_config(args.config))
    print(json.dumps(result.summary(), indent=2))


if __name__ == "__main__":
    main()
