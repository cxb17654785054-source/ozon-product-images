"""Build a read-only operator brief for positive Ozon category/type evidence collection."""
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
DEFAULT_GAP_REPORT_NAME = "category_type_resolution_gap_report_read_only.json"
DEFAULT_OUTPUT_NAME = "category_type_positive_evidence_brief_read_only.json"
DEFAULT_INPUT_TEMPLATE_NAME = "positive_category_type_pairs_input.json"
DEFAULT_INPUT_TEMPLATE_PATH = DEFAULT_CACHE_DIR / DEFAULT_INPUT_TEMPLATE_NAME
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}
REQUIRED_PAIR_SCHEMA = {
    "description_category_id": "positive integer",
    "type_id": "positive integer",
    "seller_ui_category_path": "non-empty string list from Seller UI unless evidence_source is successful_import",
    "evidence_source": "non-empty string",
    "checked_at": "ISO datetime",
    "successful_import_fields": "run_id, offer_id, item_status, import_status_path, payload_path",
}
SKIPPED_PAYLOAD_ROUTING = {
    "LP-3": "fix_profit_or_price_or_reject_before_category_type_work",
    "LP-4": "fix_profit_or_price_or_reject_before_category_type_work",
    "LP-5": "fix_keyword_product_mismatch_or_reject_before_category_type_work",
    "LP-6": "reject_high_review_moat_do_not_relax_threshold",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _pair_key(pair: Any) -> tuple[int | None, int | None]:
    if not isinstance(pair, dict):
        return None, None
    category_id = pair.get("description_category_id")
    type_id = pair.get("type_id")
    try:
        parsed_category_id = int(category_id) if category_id is not None else None
        parsed_type_id = int(type_id) if type_id is not None else None
    except (TypeError, ValueError):
        return None, None
    return parsed_category_id, parsed_type_id


def _candidate_pair_key(candidate: dict) -> tuple[int | None, int | None]:
    return _pair_key(
        {
            "description_category_id": candidate.get("description_category_id"),
            "type_id": candidate.get("type_id"),
        }
    )


def _brief_for_run(run: dict) -> dict | None:
    if run.get("selection_status") != "blocked":
        return None
    if "positive_import_safety_evidence" not in (run.get("evidence_gaps") or []):
        return None
    brief = run.get("manual_category_selection_brief")
    return brief if isinstance(brief, dict) else None


def _requires_positive_evidence(run: dict) -> bool:
    return _brief_for_run(run) is not None


def _is_known_bad_current_pair(current_pair: dict, candidates: list[dict]) -> bool:
    current_key = _pair_key(current_pair)
    if current_key == (None, None):
        return False
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        if _candidate_pair_key(candidate) != current_key:
            continue
        if "category_type_pair_rejected_by_ozon_import" in (candidate.get("block_reasons") or []):
            return True
    return False


def _queue_item(run: dict, brief: dict) -> dict:
    candidates = [item for item in brief.get("top_blocked_candidates") or [] if isinstance(item, dict)]
    current_pair = brief.get("current_pair") if isinstance(brief.get("current_pair"), dict) else {}
    return {
        "related_run_ids": [str(run.get("run_id"))],
        "product_names": [str(brief.get("product_name") or "").strip()],
        "current_pair": {
            "description_category_id": current_pair.get("description_category_id"),
            "type_id": current_pair.get("type_id"),
        },
        "required_evidence": list(dict.fromkeys(str(item) for item in brief.get("required_evidence") or [])),
        "top_blocked_candidates": candidates[:3],
        "must_not_record_as_positive_evidence": _is_known_bad_current_pair(current_pair, candidates),
    }


def _product_key(item: dict) -> str:
    product_names = [str(name).strip().casefold() for name in item.get("product_names") or [] if str(name).strip()]
    return " | ".join(product_names)


def _merge_queue_item(existing: dict, incoming: dict) -> None:
    existing["related_run_ids"] = list(dict.fromkeys(existing["related_run_ids"] + incoming["related_run_ids"]))
    product_names = [item for item in existing["product_names"] + incoming["product_names"] if item]
    existing["product_names"] = list(dict.fromkeys(product_names))
    evidence = existing["required_evidence"] + incoming["required_evidence"]
    existing["required_evidence"] = list(dict.fromkeys(evidence))
    existing["must_not_record_as_positive_evidence"] = (
        existing["must_not_record_as_positive_evidence"] or incoming["must_not_record_as_positive_evidence"]
    )
    seen_candidates = {
        _candidate_pair_key(candidate)
        for candidate in existing["top_blocked_candidates"]
        if isinstance(candidate, dict)
    }
    for candidate in incoming["top_blocked_candidates"]:
        key = _candidate_pair_key(candidate)
        if key in seen_candidates:
            continue
        existing["top_blocked_candidates"].append(candidate)
        seen_candidates.add(key)
    existing["top_blocked_candidates"] = existing["top_blocked_candidates"][:3]


def _manual_collection_queue(runs: list[dict]) -> list[dict]:
    by_target: dict[tuple[tuple[int | None, int | None], str], dict] = {}
    for run in runs:
        brief = _brief_for_run(run)
        if brief is None:
            continue
        item = _queue_item(run, brief)
        key = (_pair_key(item["current_pair"]), _product_key(item))
        if key not in by_target:
            by_target[key] = item
        else:
            _merge_queue_item(by_target[key], item)
    return list(by_target.values())


def build_positive_evidence_brief(
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    gap_report_path: Path | None = None,
    output_path: Path | None = None,
    input_template_path: Path = DEFAULT_INPUT_TEMPLATE_PATH,
) -> dict:
    """Write a read-only brief that tells the operator which positive evidence to collect next."""
    preflight_dir = Path(preflight_dir)
    gap_path = gap_report_path or preflight_dir / DEFAULT_GAP_REPORT_NAME
    gap_report = _load_json(gap_path)
    if not isinstance(gap_report, dict):
        raise ValueError("gap report must contain a JSON object")

    runs = [run for run in gap_report.get("runs") or [] if isinstance(run, dict)]
    queue = _manual_collection_queue(runs)
    unique_pair_keys = {
        _pair_key(item.get("current_pair"))
        for item in queue
        if isinstance(item, dict)
    }
    skipped_count = sum(1 for run in runs if run.get("selection_status") == "payload_skipped_by_preflight")
    missing_count = sum(1 for run in runs if run.get("selection_status") == "missing_payload")
    report_path = output_path or preflight_dir / DEFAULT_OUTPUT_NAME
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "gap_report_path": str(gap_path),
        "output_path": str(report_path),
        "target_positive_evidence_input_path": str(input_template_path),
        "batch_summary": gap_report.get("batch_summary") or {},
        "summary": {
            "blocked_runs_requiring_positive_evidence": sum(1 for run in runs if _requires_positive_evidence(run)),
            "unique_current_pair_count": len(unique_pair_keys),
            "collection_target_count": len(queue),
            "skipped_payload_count": skipped_count,
            "missing_payload_count": missing_count,
        },
        "required_pair_schema": dict(REQUIRED_PAIR_SCHEMA),
        "manual_collection_queue": queue,
        "skipped_payload_routing": dict(SKIPPED_PAYLOAD_ROUTING),
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--gap-report-path", type=Path, default=None)
    parser.add_argument("--output-path", type=Path, default=None)
    parser.add_argument("--input-template-path", type=Path, default=DEFAULT_INPUT_TEMPLATE_PATH)
    args = parser.parse_args(argv)
    default_input_template_path = DEFAULT_INPUT_TEMPLATE_PATH
    input_template_path = args.input_template_path
    if input_template_path == default_input_template_path:
        input_template_path = args.cache_dir / DEFAULT_INPUT_TEMPLATE_NAME

    report = build_positive_evidence_brief(
        preflight_dir=args.preflight_dir,
        gap_report_path=args.gap_report_path,
        output_path=args.output_path,
        input_template_path=input_template_path,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "summary": report["summary"],
                "target_positive_evidence_input_path": report["target_positive_evidence_input_path"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
