# -*- coding: utf-8 -*-
"""Summarize the remaining semi-auto new candidate refill gap."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_INTAKE_REPORT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_new_candidate_collection_intake_report.json"
)
DEFAULT_VALIDATION_REPORT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_new_candidate_input_validation_report.json"
)
DEFAULT_OUTPUT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_new_candidate_refill_gap_report.json"
)
MINIMUM_REQUIRED = 12
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "account_write_performed": False,
    "final_upload_performed": False,
    "db_write_performed": False,
    "api_key_or_cookie_read": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _ready_product_ids(validation_report: dict[str, Any]) -> list[int]:
    ready_ids: list[int] = []
    for item in validation_report.get("candidate_reports", []):
        if not isinstance(item, dict) or not item.get("ready_for_local_import"):
            continue
        product_id = item.get("product_id")
        if isinstance(product_id, int) and not isinstance(product_id, bool):
            ready_ids.append(product_id)
    return ready_ids


def _missing_slots(validation_report: dict[str, Any]) -> list[dict[str, Any]]:
    missing: list[dict[str, Any]] = []
    for item in validation_report.get("candidate_reports", []):
        if not isinstance(item, dict) or item.get("ready_for_local_import"):
            continue
        missing.append(
            {
                "slot": item.get("slot"),
                "product_id": item.get("product_id"),
                "blockers": item.get("blockers", []),
            }
        )
    return missing


def build_semiauto_new_candidate_refill_gap_report(
    intake_report_path: Path = DEFAULT_INTAKE_REPORT_PATH,
    validation_report_path: Path = DEFAULT_VALIDATION_REPORT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Write a read-only summary of how many new 1688 candidates are still missing."""
    intake_report = _read_json(intake_report_path)
    validation_report = _read_json(validation_report_path)

    ready_ids = _ready_product_ids(validation_report)
    missing_slots = _missing_slots(validation_report)
    ready_count = int(validation_report.get("ready_for_local_import_count") or len(ready_ids))
    missing_count = max(0, MINIMUM_REQUIRED - ready_count)
    status = "ready_for_local_import" if ready_count >= MINIMUM_REQUIRED and not missing_slots else "blocked"

    report = {
        "generated_at": _utc_now(),
        "status": status,
        "blocker": None if status == "ready_for_local_import" else "needs_more_1688_candidate_facts",
        "read_only": True,
        "minimum_required": MINIMUM_REQUIRED,
        "ready_for_local_import_count": ready_count,
        "missing_ready_candidate_count": missing_count,
        "ready_product_ids": ready_ids,
        "missing_slots": missing_slots,
        "source_reports": {
            "collection_intake_report": str(intake_report_path),
            "input_validation_report": str(validation_report_path),
        },
        "collection_intake": {
            "status": intake_report.get("status"),
            "ready_from_collection_count": intake_report.get("ready_from_collection_count"),
            "filled_slot_count": intake_report.get("filled_slot_count"),
            "missing_ready_candidate_count": intake_report.get("missing_ready_candidate_count"),
        },
        "safety_flags": SAFETY_FLAGS,
        "next_step": (
            "run local SQLite import"
            if status == "ready_for_local_import"
            else "collect or paste 5 more real detail.1688.com product facts with price, weight, length, "
            "width, height, supplier, URL, and image"
        ),
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build semi-auto new candidate refill gap report.")
    parser.add_argument("--intake-report", type=Path, default=DEFAULT_INTAKE_REPORT_PATH)
    parser.add_argument("--validation-report", type=Path, default=DEFAULT_VALIDATION_REPORT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    report = build_semiauto_new_candidate_refill_gap_report(
        intake_report_path=args.intake_report,
        validation_report_path=args.validation_report,
        output_path=args.output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "ready_for_local_import_count": report["ready_for_local_import_count"],
                "missing_ready_candidate_count": report["missing_ready_candidate_count"],
                "blocker": report["blocker"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
