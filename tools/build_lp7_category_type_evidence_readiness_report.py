"""Build a read-only LP-7 category/type evidence readiness report."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_CACHE_DIR = Path("data/ozon_metadata")
DEFAULT_OUTPUT_NAME = "lp7_category_type_evidence_readiness_report_read_only.json"
DEFAULT_RUN_ID = "LP-7-20260603121221"
DEFAULT_FAMILY_KEY = "игрушка_собак"
COLLECTED_FIELDS = [
    "collected_description_category_id",
    "collected_type_id",
    "collected_seller_ui_category_path",
    "evidence_source",
    "checked_at",
]
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
    "mapping_write_performed": False,
}
REQUIRED_NEXT_EVIDENCE = [
    "one_import_safe_description_category_id",
    "one_import_safe_type_id",
    "exact_seller_ui_category_path_or_successful_import_proof",
    "read_only_attribute_metadata_probe_for_the_exact_pair",
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _pair_key(data: dict | None) -> tuple[int | None, int | None]:
    if not isinstance(data, dict):
        return None, None
    try:
        category_id = data.get("description_category_id")
        type_id = data.get("type_id")
        parsed_category_id = int(category_id) if category_id not in (None, "") else None
        parsed_type_id = int(type_id) if type_id not in (None, "") else None
    except (TypeError, ValueError):
        return None, None
    return parsed_category_id, parsed_type_id


def _split_compact(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [part.strip() for part in str(value or "").split("|") if part.strip()]


def _status_items(import_status: Any) -> list[dict]:
    if not isinstance(import_status, dict):
        return []
    result = import_status.get("status_result", {}).get("result", {})
    return [item for item in result.get("items") or [] if isinstance(item, dict)]


def _import_feedback(import_status: Any) -> dict:
    items = _status_items(import_status)
    errors: list[dict] = []
    for item in items:
        errors.extend(error for error in item.get("errors") or [] if isinstance(error, dict))
    error_codes = list(dict.fromkeys(str(error.get("code")) for error in errors if error.get("code")))
    fields = list(dict.fromkeys(str(error.get("field")) for error in errors if error.get("field")))
    first_item = items[0] if items else {}
    return {
        "status_file_present": isinstance(import_status, dict),
        "offer_id": first_item.get("offer_id"),
        "product_id": first_item.get("product_id"),
        "item_status": first_item.get("status"),
        "error_codes": error_codes,
        "error_fields": fields,
        "has_description_type_error": "description_category_has_no_description_type" in error_codes,
    }


def _product_list_feedback(product_list: Any) -> dict:
    items: list[dict] = []
    if isinstance(product_list, dict):
        result = product_list.get("product_list_result", {}).get("result", {})
        items = [item for item in result.get("items") or [] if isinstance(item, dict)]
    first_item = items[0] if items else {}
    return {
        "product_list_file_present": isinstance(product_list, dict),
        "item_count": len(items),
        "offer_id": first_item.get("offer_id"),
        "product_id": first_item.get("product_id"),
        "archived": bool(first_item.get("archived")) if first_item else False,
    }


def _brand_policy(payload: dict) -> str:
    for attribute in payload.get("attributes") or []:
        if not isinstance(attribute, dict):
            continue
        if str(attribute.get("id")) != "85":
            continue
        values = attribute.get("values") or []
        if any(isinstance(value, dict) and value.get("value") == "Нет бренда" for value in values):
            return "no_brand"
    return "unknown"


def _is_pair_in_pairs(pair: tuple[int | None, int | None], pairs: list[dict]) -> bool:
    if pair == (None, None):
        return False
    return any(_pair_key(item) == pair for item in pairs if isinstance(item, dict))


def _positive_evidence_library(data: Any, current_pair: tuple[int | None, int | None], family_key: str) -> dict:
    pairs = [pair for pair in (data or {}).get("pairs", []) if isinstance(pair, dict)] if isinstance(data, dict) else []
    matching_family_pairs = [
        pair for pair in pairs if str(pair.get("family_key") or pair.get("source_family") or "") == family_key
    ]
    return {
        "library_present": isinstance(data, dict),
        "pair_count": len(pairs),
        "matching_current_pair_count": sum(1 for pair in pairs if _pair_key(pair) == current_pair),
        "matching_family_pair_count": len(matching_family_pairs),
        "matching_family_pairs": matching_family_pairs,
    }


def _rejected_pair_evidence(data: Any, current_pair: tuple[int | None, int | None]) -> dict:
    pairs = [pair for pair in (data or {}).get("pairs", []) if isinstance(pair, dict)] if isinstance(data, dict) else []
    matching_pairs = [pair for pair in pairs if _pair_key(pair) == current_pair]
    return {
        "library_present": isinstance(data, dict),
        "pair_count": len(pairs),
        "matching_current_pair_count": len(matching_pairs),
        "matching_current_pairs": matching_pairs,
    }


def _candidate_report(data: Any) -> dict:
    if not isinstance(data, dict):
        return {
            "file_present": False,
            "candidate_count": 0,
            "safe_candidate_count": 0,
            "recommended_candidate": None,
            "selection_status": "missing",
            "blocking_reasons": ["missing_candidate_report"],
        }
    return {
        "file_present": True,
        "candidate_count": int(data.get("candidate_count") or 0),
        "safe_candidate_count": int(data.get("safe_candidate_count") or 0),
        "recommended_candidate": data.get("recommended_candidate"),
        "selection_status": data.get("selection_status"),
        "blocking_reasons": data.get("blocking_reasons") or [],
        "candidate_block_summary": data.get("candidate_block_summary") or {},
    }


def _seller_tree_snapshot(data: Any) -> dict:
    summary = data.get("summary") if isinstance(data, dict) else {}
    if not isinstance(summary, dict):
        summary = {}
    return {
        "file_present": isinstance(data, dict),
        "evidence_status": summary.get("evidence_status") or "missing",
        "visible_path_candidate_count": int(summary.get("visible_path_candidate_count") or 0),
        "focus_path_candidate_count": int(summary.get("focus_path_candidate_count") or 0),
        "has_positive_description_category_id": bool(summary.get("has_positive_description_category_id")),
        "has_positive_type_id": bool(summary.get("has_positive_type_id")),
        "usable_positive_evidence_count": int(summary.get("usable_positive_evidence_count") or 0),
        "required_evidence_still_missing": data.get("required_evidence_still_missing") if isinstance(data, dict) else [],
    }


def _family_workbook(data: Any, run_id: str, family_key: str) -> dict:
    rows = data.get("rows") if isinstance(data, dict) else []
    if not isinstance(rows, list):
        rows = []
    matched: dict | None = None
    for row in rows:
        if not isinstance(row, dict):
            continue
        sample_run_ids = _split_compact(row.get("sample_run_ids"))
        if row.get("family_key") == family_key or run_id in sample_run_ids:
            matched = row
            break
    if not matched:
        return {
            "workbook_present": isinstance(data, dict),
            "row_present": False,
            "row_id": None,
            "family_key": family_key,
            "is_complete": False,
            "fields_to_fill": list(COLLECTED_FIELDS),
            "required_evidence": [],
        }
    fields_to_fill = [field for field in COLLECTED_FIELDS if not str(matched.get(field) or "").strip()]
    return {
        "workbook_present": True,
        "row_present": True,
        "row_id": matched.get("row_id"),
        "family_key": matched.get("family_key"),
        "sample_run_ids": _split_compact(matched.get("sample_run_ids")),
        "is_complete": not fields_to_fill,
        "fields_to_fill": fields_to_fill,
        "required_evidence": _split_compact(matched.get("required_evidence")),
        "collected_description_category_id": matched.get("collected_description_category_id"),
        "collected_type_id": matched.get("collected_type_id"),
        "collected_seller_ui_category_path": matched.get("collected_seller_ui_category_path"),
        "evidence_source": matched.get("evidence_source"),
        "checked_at": matched.get("checked_at"),
    }


def _current_payload(payload: dict, current_pair_status: str) -> dict:
    return {
        "offer_id": payload.get("offer_id"),
        "name": payload.get("name"),
        "description_category_id": payload.get("description_category_id"),
        "type_id": payload.get("type_id"),
        "current_pair_status": current_pair_status,
        "brand_policy": _brand_policy(payload),
    }


def _readiness_status(
    current_pair_status: str,
    candidate: dict,
    positive: dict,
    family_workbook: dict,
    seller_snapshot: dict,
) -> tuple[str, list[str]]:
    blockers: list[str] = []
    if current_pair_status == "rejected_by_ozon_import":
        blockers.append("current_pair_rejected_by_ozon_import")
    if candidate["safe_candidate_count"] <= 0:
        blockers.append("no_safe_candidate_from_official_metadata")
    if positive["matching_family_pair_count"] <= 0:
        blockers.append("no_positive_family_pair")
    if not family_workbook["is_complete"]:
        blockers.append("family_workbook_row_incomplete")
    if seller_snapshot["usable_positive_evidence_count"] <= 0:
        blockers.append("seller_tree_snapshot_not_positive_evidence")
    return ("blocked" if blockers else "ready_for_local_mapping_approval", blockers)


def build_readiness_report(
    run_id: str = DEFAULT_RUN_ID,
    family_key: str = DEFAULT_FAMILY_KEY,
    preflight_dir: Path | str = DEFAULT_PREFLIGHT_DIR,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    output_path: Path | str | None = None,
) -> dict:
    """Write a read-only report for the exact LP-7 category/type evidence gap."""
    preflight_path = Path(preflight_dir)
    cache_path = Path(cache_dir)
    run_dir = preflight_path / run_id
    report_path = Path(output_path) if output_path else run_dir / DEFAULT_OUTPUT_NAME

    payload = _load_json(run_dir / "payload.json") or {}
    if not isinstance(payload, dict):
        raise ValueError("payload.json must contain a JSON object")
    current_pair = _pair_key(payload)
    import_feedback = _import_feedback(_load_json(run_dir / "guarded_submit_import_status.json"))
    product_list_feedback = _product_list_feedback(_load_json(run_dir / "guarded_submit_product_list_check.json"))
    rejected = _rejected_pair_evidence(_load_json(cache_path / "rejected_category_type_pairs.json"), current_pair)
    current_pair_status = (
        "rejected_by_ozon_import"
        if import_feedback["has_description_type_error"] or rejected["matching_current_pair_count"] > 0
        else "unverified"
    )
    positive = _positive_evidence_library(
        _load_json(cache_path / "positive_category_type_pairs.json"),
        current_pair,
        family_key,
    )
    candidate = _candidate_report(_load_json(run_dir / "pet_category_type_candidates_read_only.json"))
    seller_snapshot = _seller_tree_snapshot(_load_json(run_dir / "seller_category_tree_path_snapshot_read_only.json"))
    family = _family_workbook(
        _load_json(cache_path / "category_family_approval_workbook_read_only.json"),
        run_id,
        family_key,
    )
    readiness_status, blockers = _readiness_status(
        current_pair_status=current_pair_status,
        candidate=candidate,
        positive=positive,
        family_workbook=family,
        seller_snapshot=seller_snapshot,
    )
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "run_id": run_id,
        "family_key": family_key,
        "output_path": str(report_path),
        "summary": {
            "readiness_status": readiness_status,
            "can_promote_mapping": readiness_status == "ready_for_local_mapping_approval",
            "blockers": blockers,
        },
        "current_payload": _current_payload(payload, current_pair_status),
        "import_feedback": import_feedback,
        "product_list_feedback": product_list_feedback,
        "rejected_pair_evidence": rejected,
        "candidate_report": candidate,
        "seller_tree_snapshot": seller_snapshot,
        "positive_evidence_library": positive,
        "family_workbook": family,
        "required_next_evidence": list(REQUIRED_NEXT_EVIDENCE),
        "next_action": "fill_family_workbook_with_one_verified_dog_toy_pair_then_dry_run_converter",
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id", nargs="?", default=DEFAULT_RUN_ID)
    parser.add_argument("--family-key", default=DEFAULT_FAMILY_KEY)
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--output-path", type=Path, default=None)
    args = parser.parse_args(argv)

    report = build_readiness_report(
        run_id=args.run_id,
        family_key=args.family_key,
        preflight_dir=args.preflight_dir,
        cache_dir=args.cache_dir,
        output_path=args.output_path,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "run_id": report["run_id"],
                "family_key": report["family_key"],
                "summary": report["summary"],
                "required_next_evidence": report["required_next_evidence"],
                "next_action": report["next_action"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
