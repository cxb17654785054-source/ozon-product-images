# -*- coding: utf-8 -*-
"""Validate filled semi-auto 1688 candidate input before any local DB import."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


DEFAULT_INPUT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_template.json"
)
DEFAULT_OUTPUT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_validation_report.json"
)
MINIMUM_CANDIDATES = 12
FORBIDDEN_PAIR = ("17028968", "95238")
FORBIDDEN_TRUE_FLAGS = {
    "ozon_write_performed",
    "price_write_performed",
    "stock_write_performed",
    "warehouse_write_performed",
    "account_write_performed",
    "final_upload_performed",
    "db_write_performed",
    "api_key_or_cookie_read",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _is_positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _is_non_empty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _has_valid_1688_url(value: Any) -> bool:
    if not _is_non_empty_text(value):
        return False
    parsed = urlparse(value.strip())
    host = parsed.netloc.lower()
    return parsed.scheme in {"http", "https"} and ("1688.com" in host)


def _has_image_fact(candidate: dict[str, Any]) -> bool:
    if _is_non_empty_text(candidate.get("main_image")):
        return True
    images = candidate.get("images")
    return isinstance(images, list) and any(_is_non_empty_text(image) for image in images)


def _candidate_pair(candidate: dict[str, Any]) -> tuple[str | None, str | None]:
    description_category_id = candidate.get("description_category_id")
    type_id = candidate.get("type_id")
    if description_category_id is None and isinstance(candidate.get("ozon_mapping"), dict):
        description_category_id = candidate["ozon_mapping"].get("description_category_id")
    if type_id is None and isinstance(candidate.get("ozon_mapping"), dict):
        type_id = candidate["ozon_mapping"].get("type_id")
    return (
        None if description_category_id is None else str(description_category_id),
        None if type_id is None else str(type_id),
    )


def _validate_candidate(candidate: dict[str, Any], excluded_old_product_ids: set[int]) -> list[str]:
    blockers: list[str] = []
    slot = candidate.get("slot", "unknown")

    product_id = candidate.get("product_id")
    if product_id is not None:
        if not isinstance(product_id, int) or isinstance(product_id, bool):
            blockers.append(f"slot_{slot}:product_id_must_be_integer_when_present")
        elif product_id in excluded_old_product_ids:
            blockers.append(f"slot_{slot}:old_product_id_reused")

    required_numbers = {
        "price_cny": "price_fact_missing",
        "weight_g": "weight_fact_missing",
        "length_cm": "dimension_length_missing",
        "width_cm": "dimension_width_missing",
        "height_cm": "dimension_height_missing",
    }
    for field_name, blocker in required_numbers.items():
        if not _is_positive_number(candidate.get(field_name)):
            blockers.append(f"slot_{slot}:{blocker}")

    if not _is_non_empty_text(candidate.get("supplier")):
        blockers.append(f"slot_{slot}:supplier_identity_missing")
    if not _has_valid_1688_url(candidate.get("url_1688")):
        blockers.append(f"slot_{slot}:url_1688_invalid")
    if not _has_image_fact(candidate):
        blockers.append(f"slot_{slot}:main_image_or_images_missing")

    if _candidate_pair(candidate) == FORBIDDEN_PAIR:
        blockers.append(f"slot_{slot}:forbidden_pair_17028968_95238")

    return blockers


def validate_semiauto_new_candidate_input(
    input_path: Path = DEFAULT_INPUT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Validate a filled candidate input template and write a read-only report."""
    source = _read_json(input_path)
    candidates = source.get("candidates")
    blockers: list[str] = []
    candidate_reports: list[dict[str, Any]] = []

    if not isinstance(candidates, list):
        candidates = []
        blockers.append("candidates_must_be_list")
    if len(candidates) < MINIMUM_CANDIDATES:
        blockers.append("minimum_12_candidates_required")

    excluded_old_product_ids = {
        product_id
        for product_id in source.get("excluded_old_product_ids", [])
        if isinstance(product_id, int) and not isinstance(product_id, bool)
    }

    safety_flags = source.get("safety_flags") or {}
    for flag_name in sorted(FORBIDDEN_TRUE_FLAGS):
        if safety_flags.get(flag_name) is not False:
            blockers.append(f"safety_flag_must_remain_false:{flag_name}")

    for candidate in candidates:
        if not isinstance(candidate, dict):
            blockers.append("candidate_must_be_object")
            continue
        candidate_blockers = _validate_candidate(candidate, excluded_old_product_ids)
        candidate_reports.append(
            {
                "slot": candidate.get("slot"),
                "product_id": candidate.get("product_id"),
                "ready_for_local_import": not candidate_blockers,
                "blockers": candidate_blockers,
            }
        )
        blockers.extend(candidate_blockers)

    ready_count = sum(1 for item in candidate_reports if item["ready_for_local_import"])
    status = "ready_for_local_import" if not blockers and ready_count >= MINIMUM_CANDIDATES else "blocked"
    report = {
        "generated_at": _utc_now(),
        "status": status,
        "read_only": True,
        "source_input": str(input_path),
        "candidate_count": len(candidates),
        "ready_for_local_import_count": ready_count,
        "blocked_count": len(candidate_reports) - ready_count,
        "blockers": sorted(set(blockers)),
        "candidate_reports": candidate_reports,
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "final_upload_performed": False,
            "db_write_performed": False,
            "api_key_or_cookie_read": False,
        },
        "next_step": (
            "import into local SQLite idempotently only after status is ready_for_local_import"
            if status == "ready_for_local_import"
            else "fill or repair real 1688 candidate facts before any database import"
        ),
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate filled semi-auto 1688 candidate input.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    report = validate_semiauto_new_candidate_input(input_path=args.input, output_path=args.output)
    print(
        json.dumps(
            {
                "status": report["status"],
                "candidate_count": report["candidate_count"],
                "ready_for_local_import_count": report["ready_for_local_import_count"],
                "blocked_count": report["blocked_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
