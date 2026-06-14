"""Build a local approval JSON template for one Ozon product-family mapping."""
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

from app.services.ozon_category_family_mapping import DEFAULT_AUTO_MAP_CONFIDENCE, SAFETY_FLAGS


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _load_report(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("batch report must be a JSON object")
    return data


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if item not in (None, "")]


def _find_review_item(batch_report: dict, family_key: str | None, run_id: str | None) -> tuple[dict | None, str | None]:
    queue = batch_report.get("family_review_queue")
    if not isinstance(queue, list):
        queue = []

    for item in queue:
        if not isinstance(item, dict):
            continue
        item_family_key = str(item.get("family_key") or "")
        if family_key and item_family_key == family_key:
            return item, item_family_key
        if run_id and run_id in _string_list(item.get("run_ids")):
            return item, item_family_key
    return None, family_key


def build_approval_template(batch_report: dict, family_key: str | None = None, run_id: str | None = None) -> dict:
    review_item, resolved_family_key = _find_review_item(batch_report, family_key, run_id)

    if review_item is None:
        return {
            "success": False,
            "status": "rejected",
            "error_code": "category_family_review_item_not_found" if family_key else "category_family_run_id_not_found",
            "family_key": resolved_family_key,
            "run_id": run_id,
            "local_template_write_performed": False,
            "safety_flags": dict(SAFETY_FLAGS),
        }

    source_family = str(review_item.get("source_family") or resolved_family_key)
    return {
        "success": True,
        "status": "template_created",
        "generated_at": _utc_now(),
        "family_key": resolved_family_key,
        "source_family": source_family,
        "source_category": "",
        "normalized_keywords": [],
        "description_category_id": None,
        "type_id": None,
        "type_name": "",
        "seller_ui_category_path": [],
        "evidence_source": "",
        "checked_at": "",
        "confidence": DEFAULT_AUTO_MAP_CONFIDENCE,
        "review_reason": review_item.get("reason"),
        "sample_run_ids": _string_list(review_item.get("run_ids")),
        "sample_payload_paths": _string_list(review_item.get("sample_payload_paths")),
        "required_evidence": _string_list(review_item.get("required_evidence")),
        "safety_flags": dict(SAFETY_FLAGS),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-report", type=Path, required=True)
    selector = parser.add_mutually_exclusive_group(required=True)
    selector.add_argument("--family-key")
    selector.add_argument("--run-id")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    template = build_approval_template(_load_report(args.batch_report), family_key=args.family_key, run_id=args.run_id)
    if template["success"]:
        _write_json_atomic(args.output, template)

    print(
        json.dumps(
            {
                "success": template["success"],
                "status": template["status"],
                "family_key": template.get("family_key"),
                "error_code": template.get("error_code"),
                "template_path": str(args.output) if template["success"] else None,
                "local_template_write_performed": bool(template["success"]),
                "safety_flags": template["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if template["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
