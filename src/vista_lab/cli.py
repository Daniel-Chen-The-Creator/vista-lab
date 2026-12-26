"""Command-line entry points."""

import argparse
from pathlib import Path
from uuid import uuid4

from .quick import quick


def main() -> int:
    parser = argparse.ArgumentParser(prog="vista-lab")
    sub = parser.add_subparsers(dest="task", required=True)
    demo = sub.add_parser("demo")
    demo.add_argument("--seed", type=int, default=42)
    demo.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    print(quick(Path("results") / uuid4().hex, args.seed))
    return 0
