# -*- coding: utf-8 -*-
"""Write an executable low-review-moat refill package from the latest acceptance artifact."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.low_review_moat_refill_package import write_low_review_moat_refill_package  # noqa: E402
from app.services.low_review_moat_replacement_planner import read_latest_low_review_moat_replacement_plan  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build a local low-review-moat refill package.")
    parser.add_argument(
        "--acceptance-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "operator_acceptance",
        help="Directory containing */operator_acceptance_report.json artifacts.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "operator_acceptance" / "LOW_REVIEW_MOAT_REFILL_PACKAGE",
        help="Directory that will receive the package JSON and per-product templates.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    replacement_plan = read_latest_low_review_moat_replacement_plan(args.acceptance_dir)
    package = write_low_review_moat_refill_package(replacement_plan, args.output_dir)
    print(json.dumps(package, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
