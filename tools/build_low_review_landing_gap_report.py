# -*- coding: utf-8 -*-
"""Build a local landing gap report for low-review-moat refill execution."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_PACKAGE_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "low_review_moat_refill_package.json"
)
DEFAULT_VALIDATION_REPORT_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "low_review_moat_refill_validation_report.json"
)
DEFAULT_OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "landing_gap_report.json"
)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def _first_number(items: list[dict[str, Any]], key: str, default: int | float) -> int | float:
    for item in items:
        value = item.get(key)
        if isinstance(value, int | float):
            return value
    return default


def build_landing_gap_report(
    package: dict[str, Any],
    validation_report: dict[str, Any],
    *,
    validation_report_path: Path | None = None,
) -> dict[str, Any]:
    items = [item for item in validation_report.get("items") or [] if isinstance(item, dict)]
    blocked_items = [item for item in items if item.get("status") != "import_ready"]
    missing_ids = sorted(
        int(item["product_id"])
        for item in blocked_items
        if isinstance(item.get("product_id"), int)
    )
    error_codes = sorted(
        {
            str(error.get("code"))
            for item in blocked_items
            for error in item.get("errors") or []
            if isinstance(error, dict) and error.get("code")
        }
    )
    ready_for_import_count = int(validation_report.get("ready_for_import_count") or 0)
    blocked_count = int(validation_report.get("blocked_count") or 0)
    all_ready_for_import = bool(validation_report.get("all_ready_for_import"))
    can_proceed_to_import = all_ready_for_import and ready_for_import_count > 0 and blocked_count == 0
    return {
        "success": True,
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "source_package_path": package.get("package_path"),
        "source_validation_report_path": str(validation_report_path) if validation_report_path else None,
        "collection_item_count": int(validation_report.get("collection_item_count") or 0),
        "ready_for_import_count": ready_for_import_count,
        "blocked_count": blocked_count,
        "can_proceed_to_import": can_proceed_to_import,
        "can_proceed_to_guarded_dry_run": False,
        "missing_real_evidence_product_ids": missing_ids,
        "blocking_error_codes": error_codes,
        "required_samples_per_product": int(_first_number(items, "required_public_review_sample_size", 3)),
        "target_rating_min": float(_first_number(items, "target_rating_min", 4.0)),
        "target_review_count_max": int(_first_number(items, "target_review_count_max", 1000)),
        "next_commands": {
            "dry_run_fill": (
                "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
                "tools\\fill_low_review_moat_refill_samples.py --input "
                "data\\operator_acceptance\\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\\pasted_low_review_samples.json"
            ),
            "write_fill": (
                "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
                "tools\\fill_low_review_moat_refill_samples.py --input "
                "data\\operator_acceptance\\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\\pasted_low_review_samples.json --write"
            ),
            "validate": (
                "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
                "tools\\validate_low_review_moat_refill_samples.py --output "
                "data\\operator_acceptance\\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\\low_review_moat_refill_validation_report.json"
            ),
            "import_and_recheck": (
                "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
                "tools\\import_low_review_moat_refill_samples.py --validation-output "
                "data\\operator_acceptance\\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\\low_review_moat_refill_validation_report.json "
                "--import-output "
                "data\\operator_acceptance\\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\\low_review_moat_refill_import_report.json "
                "--acceptance-output-dir data\\operator_acceptance\\LOW_REVIEW_MOAT_REFILL_IMPORTED_20260602"
            ),
        },
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a low-review landing gap report from current refill validation.")
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE_PATH)
    parser.add_argument("--validation-report", type=Path, default=DEFAULT_VALIDATION_REPORT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args(argv)

    try:
        package = _load_json(args.package)
        validation_report = _load_json(args.validation_report)
        report = build_landing_gap_report(package, validation_report, validation_report_path=args.validation_report)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        report = {
            "success": False,
            "errors": [{"code": "LANDING_GAP_REPORT_INPUT_INVALID", "message": str(exc)}],
            "read_only": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
