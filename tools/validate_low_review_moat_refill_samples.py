# -*- coding: utf-8 -*-
"""Validate low-review-moat refill sample JSON files before import."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.low_review_moat_refill_validation import validate_low_review_moat_refill_package  # noqa: E402

DEFAULT_PACKAGE_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "low_review_moat_refill_package.json"
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate all low-review-moat refill public review samples.")
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE_PATH)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--fail-on-blocked", action="store_true")
    args = parser.parse_args(argv)

    package = json.loads(args.package.read_text(encoding="utf-8"))
    if isinstance(package, dict) and not package.get("package_path"):
        package["package_path"] = str(args.package)
    report = validate_low_review_moat_refill_package(package)

    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    if args.fail_on_blocked and not report["all_ready_for_import"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

