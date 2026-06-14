# -*- coding: utf-8 -*-
"""Print a read-only repair plan for the latest operator candidate queue."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.candidate_queue_repair_planner import read_latest_candidate_repair_plan  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Plan local repair tasks from the latest candidate queue.")
    parser.add_argument(
        "--acceptance-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "operator_acceptance",
        help="Directory containing */operator_acceptance_report.json artifacts.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional JSON output path. If omitted, only stdout is written.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    plan = read_latest_candidate_repair_plan(args.acceptance_dir)
    payload = json.dumps(plan, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
