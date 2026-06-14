# -*- coding: utf-8 -*-
"""Build a read-only gap report for operator acceptance guarded dry-run blockers."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ACCEPTANCE_ROOT = PROJECT_ROOT / "data" / "operator_acceptance"
REJECTED_CATEGORY_TYPE_PAIRS = {("17028968", "95238")}
FORBIDDEN_PAYLOAD_KEYS = ("stock", "stocks", "warehouse", "warehouse_id")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _latest_acceptance_report(root: Path) -> Path:
    reports = sorted(
        root.glob("*/operator_acceptance_report.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not reports:
        raise FileNotFoundError(f"No operator_acceptance_report.json found under {root}")
    return reports[0]


def _payload_contains_forbidden_keys(payload: dict[str, Any] | None) -> bool:
    if not payload:
        return False
    lower = json.dumps(payload, ensure_ascii=False).lower()
    return any(key in lower for key in FORBIDDEN_PAYLOAD_KEYS)


def _category_pair(payload: dict[str, Any] | None) -> tuple[str | None, str | None]:
    if not payload:
        return None, None
    category_id = payload.get("description_category_id")
    type_id = payload.get("type_id")
    return (
        str(category_id) if category_id not in (None, "") else None,
        str(type_id) if type_id not in (None, "") else None,
    )


def _preflight_blockers(item: dict[str, Any]) -> list[str]:
    report = item.get("preflight_report") or {}
    blockers = report.get("blockers") or []
    return [str(blocker) for blocker in blockers]


def _missing_fact_classes(blockers: list[str]) -> list[str]:
    joined = "\n".join(blockers).lower()
    classes: list[str] = []
    if "price" in joined or "sell price" in joined or "价格" in joined:
        classes.append("price_fact")
    if "weight" in joined or "重量" in joined:
        classes.append("weight_fact")
    if (
        "dimension" in joined
        or "length" in joined
        or "width" in joined
        or "height" in joined
        or "尺寸" in joined
        or "长度" in joined
        or "宽度" in joined
        or "高度" in joined
    ):
        classes.append("dimension_facts")
    if "logistics" in joined or "物流" in joined:
        classes.append("logistics_facts")
    return classes


def _gap_classes(item: dict[str, Any]) -> list[str]:
    payload = item.get("payload_preview")
    pair = _category_pair(payload)
    blockers = _preflight_blockers(item)
    classes: list[str] = []
    if pair in REJECTED_CATEGORY_TYPE_PAIRS:
        classes.append("rejected_category_type_pair")
    classes.extend(_missing_fact_classes(blockers))
    if _payload_contains_forbidden_keys(payload):
        classes.append("forbidden_stock_or_warehouse_payload_field")
    if item.get("ready_for_preflight") and not item.get("preflight_report"):
        classes.append("missing_preflight_report")
    if item.get("ready_for_preflight") is False:
        classes.append("not_ready_for_preflight")
    return list(dict.fromkeys(classes))


def _next_action(gap_classes: list[str]) -> str:
    if "forbidden_stock_or_warehouse_payload_field" in gap_classes:
        return "stop_and_remove_forbidden_payload_fields"
    if "rejected_category_type_pair" in gap_classes:
        if any(cls in gap_classes for cls in ("price_fact", "weight_fact", "dimension_facts", "logistics_facts")):
            return "collect_safe_category_type_pair_then_repair_missing_commercial_or_logistics_facts"
        return "collect_safe_category_type_pair_before_guarded_dry_run"
    if any(cls in gap_classes for cls in ("price_fact", "weight_fact", "dimension_facts", "logistics_facts")):
        return "repair_missing_commercial_or_logistics_facts_before_guarded_dry_run"
    return "inspect_preflight_report_before_guarded_dry_run"


def _candidate_items(report: dict[str, Any]) -> list[dict[str, Any]]:
    recommended_ids = {
        item.get("product_id")
        for item in ((report.get("candidate_queue") or {}).get("queues") or {}).get("recommend", [])
    }
    items = report.get("items") or []
    candidates = [
        item
        for item in items
        if item.get("product_id") in recommended_ids or item.get("ready_for_preflight")
    ]
    return sorted(candidates, key=lambda item: (-float(item.get("confidence_score") or 0), int(item.get("product_id") or 0)))


def build_guarded_dry_run_gap_report(
    acceptance_report_path: Path | None = None,
    acceptance_root: Path = DEFAULT_ACCEPTANCE_ROOT,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Summarize why recommended acceptance candidates cannot enter guarded dry-run."""
    source_path = acceptance_report_path or _latest_acceptance_report(acceptance_root)
    report = _read_json(source_path)
    candidates = _candidate_items(report)
    gap_items = []
    class_counts: Counter[str] = Counter()
    forbidden_count = 0

    for item in candidates:
        payload = item.get("payload_preview")
        category_id, type_id = _category_pair(payload)
        gap_classes = _gap_classes(item)
        class_counts.update(gap_classes)
        forbidden = _payload_contains_forbidden_keys(payload)
        forbidden_count += int(forbidden)
        gap_items.append(
            {
                "product_id": item.get("product_id"),
                "recommendation": ((item.get("recommendation_evidence") or {}).get("recommendation")),
                "next_operator_action": ((item.get("recommendation_evidence") or {}).get("next_operator_action")),
                "ready_for_preflight": bool(item.get("ready_for_preflight")),
                "ready_for_guarded_dry_run": bool(item.get("ready_for_guarded_dry_run")),
                "confidence_score": item.get("confidence_score"),
                "description_category_id": category_id,
                "type_id": type_id,
                "rejected_pair": (category_id, type_id) in REJECTED_CATEGORY_TYPE_PAIRS,
                "preflight_score": (item.get("preflight_report") or {}).get("score"),
                "preflight_quality_level": (item.get("preflight_report") or {}).get("quality_level"),
                "preflight_blockers": _preflight_blockers(item),
                "gap_classes": gap_classes,
                "payload_has_stock_or_warehouse": forbidden,
                "next_action": _next_action(gap_classes),
            }
        )

    closest = next((item for item in gap_items if "forbidden_stock_or_warehouse_payload_field" not in item["gap_classes"]), None)
    result = {
        "generated_at": _utc_now(),
        "source_report_path": str(source_path),
        "read_only": True,
        "summary": {
            "global_blockers": report.get("global_blockers") or [],
            "sample_count": report.get("sample_count"),
            "ready_for_preflight_count": report.get("ready_for_preflight_count"),
            "ready_for_guarded_dry_run_count": report.get("ready_for_guarded_dry_run_count"),
            "candidate_gap_count": len(gap_items),
            "forbidden_payload_candidate_count": forbidden_count,
            "closest_candidate_product_id": closest.get("product_id") if closest else None,
            "primary_blocker": "candidate_payloads_fail_preflight_guarded_dry_run_readiness",
        },
        "gap_class_counts": dict(class_counts),
        "candidates": gap_items,
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "batch_write_performed": False,
            "seller_backend_browsed": False,
            "api_key_or_cookie_read": False,
        },
        "required_next_step": "fix_candidate_payload_readiness_without_weakening_operator_acceptance_or_preflight_gates",
    }
    target = output_path or source_path.parent / "guarded_dry_run_candidate_gap_report.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only guarded dry-run candidate gap report.")
    parser.add_argument("--acceptance-report", type=Path, default=None)
    parser.add_argument("--acceptance-root", type=Path, default=DEFAULT_ACCEPTANCE_ROOT)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    report = build_guarded_dry_run_gap_report(
        acceptance_report_path=args.acceptance_report,
        acceptance_root=args.acceptance_root,
        output_path=args.output,
    )
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
