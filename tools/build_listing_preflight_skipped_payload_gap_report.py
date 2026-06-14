"""Build a read-only report for listing preflight packages skipped before payload generation."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_BATCH_REPORT_NAME = "category_type_resolution_batch_report_read_only.json"
DEFAULT_OUTPUT_NAME = "skipped_payload_gap_report_read_only.json"
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}

HARD_REJECT_CLASSES = {
    "profit_model",
    "price_band",
    "review_moat",
    "keyword_product_mismatch",
}
LOCAL_REPAIR_CLASSES = {
    "logistics_facts",
    "category_type_or_attributes",
    "content_keyword_alignment",
    "content_completeness",
    "selling_points",
    "source_backed_facts",
    "image_plan",
    "cjk_content",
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


def _resolve_path(path_value: Any, base_dir: Path) -> Path | None:
    if not path_value:
        return None
    path = Path(str(path_value))
    if path.is_absolute() or path.exists():
        return path
    resolved = base_dir / path
    if resolved.exists():
        return resolved
    return path


def _classify_blocker(blocker: str) -> list[str]:
    text = blocker.lower()
    classes: list[str] = []
    if "profit model" in text or "profit_model_" in text:
        classes.append("profit_model")
    if "market band" in text or "ozon_price_band" in text:
        classes.append("price_band")
    if "average review count" in text or "review_risk" in text:
        classes.append("review_moat")
    if "market keyword does not match collected product facts" in text:
        classes.append("keyword_product_mismatch")
    if "missing_logistics_facts" in text or "logistics risk" in text:
        classes.append("logistics_facts")
    if "category, type_id" in text or "ozon attributes are incomplete" in text:
        classes.append("category_type_or_attributes")
    if "professional attributes" in text:
        classes.append("category_type_or_attributes")
    if "source-backed listing facts" in text:
        classes.append("source_backed_facts")
    if "selling points" in text:
        classes.append("selling_points")
    if "verified market keyword" in text:
        classes.append("content_keyword_alignment")
    if "title and description must be complete" in text:
        classes.append("content_completeness")
    if "image plan" in text:
        classes.append("image_plan")
    if "cjk characters detected" in text:
        classes.append("cjk_content")
    if "blue ocean score rejected" in text or "blue_ocean_" in text:
        classes.append("blue_ocean")
    if "risk score rejected" in text or "risk_score_" in text:
        classes.append("risk_score")
    return list(dict.fromkeys(classes))


def _load_skipped_blockers(run: dict, preflight_dir: Path) -> list[str]:
    blockers = [str(item) for item in run.get("preflight_blockers") or []]
    if blockers:
        return blockers

    skipped_path = _resolve_path(run.get("payload_skipped_path"), preflight_dir.parent)
    if not skipped_path or not skipped_path.exists():
        return []
    loaded = _load_json(skipped_path)
    if not isinstance(loaded, dict):
        return []
    return [str(item) for item in loaded.get("blockers") or []]


def _repairability(classes: set[str]) -> str:
    hard_classes = classes & HARD_REJECT_CLASSES
    local_classes = classes & LOCAL_REPAIR_CLASSES
    if "review_moat" in hard_classes:
        return "hard_reject"
    if "keyword_product_mismatch" in hard_classes:
        return "hard_reject"
    if hard_classes and local_classes:
        return "hard_reject_until_business_facts_change"
    if hard_classes:
        return "hard_reject"
    if local_classes:
        return "local_repair_only"
    return "manual_review"


def _next_action(classes: set[str], repairability: str) -> str:
    if "review_moat" in classes:
        return "reject_candidate_do_not_relax_review_threshold"
    if "keyword_product_mismatch" in classes:
        return "reject_or_remap_product_keyword_before_payload_generation"
    if repairability == "hard_reject_until_business_facts_change":
        return "fix_profit_price_or_reject_before_content_category_repair"
    if {"profit_model", "price_band"} & classes:
        return "fix_unit_economics_or_reject_candidate"
    if "category_type_or_attributes" in classes:
        return "repair_local_facts_then_regenerate_payload"
    if classes & LOCAL_REPAIR_CLASSES:
        return "repair_local_content_facts_assets_then_regenerate_payload"
    return "manual_preflight_review"


def _run_entry(run: dict, preflight_dir: Path, class_counter: Counter[str]) -> dict:
    blockers = _load_skipped_blockers(run, preflight_dir=preflight_dir)
    blocker_classes: list[str] = []
    blocker_details: list[dict[str, Any]] = []
    for blocker in blockers:
        classes = _classify_blocker(blocker)
        blocker_classes.extend(classes)
        for class_name in classes:
            class_counter[class_name] += 1
        blocker_details.append({"blocker": blocker, "classes": classes})

    unique_classes = list(dict.fromkeys(blocker_classes))
    class_set = set(unique_classes)
    repairability = _repairability(class_set)
    hard_classes = [item for item in unique_classes if item in HARD_REJECT_CLASSES]
    local_classes = [item for item in unique_classes if item in LOCAL_REPAIR_CLASSES]
    return {
        "run_id": run.get("run_id"),
        "payload_skipped_reason": run.get("payload_skipped_reason") or "unknown",
        "payload_skipped_path": run.get("payload_skipped_path"),
        "blocker_count": len(blockers),
        "blocker_classes": unique_classes,
        "hard_reject_classes": hard_classes,
        "local_repair_classes": local_classes,
        "aggregate_classes": [item for item in unique_classes if item in {"blue_ocean", "risk_score"}],
        "repairability": repairability,
        "next_action": _next_action(class_set, repairability),
        "blockers": blocker_details,
    }


def _summary(runs: list[dict[str, Any]]) -> dict:
    return {
        "skipped_run_count": len(runs),
        "hard_reject_count": sum(
            1
            for item in runs
            if item.get("repairability") in {"hard_reject", "hard_reject_until_business_facts_change"}
        ),
        "repairable_after_business_fix_count": sum(
            1 for item in runs if item.get("repairability") == "hard_reject_until_business_facts_change"
        ),
        "local_repair_only_count": sum(1 for item in runs if item.get("repairability") == "local_repair_only"),
    }


def build_skipped_payload_gap_report(
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    batch_report_path: Path | None = None,
    output_path: Path | None = None,
) -> dict:
    preflight_dir = Path(preflight_dir)
    batch_path = batch_report_path or preflight_dir / DEFAULT_BATCH_REPORT_NAME
    batch_report = _load_json(batch_path)
    if not isinstance(batch_report, dict):
        raise ValueError("batch report must contain a JSON object")

    class_counter: Counter[str] = Counter()
    skipped_runs = [
        run
        for run in batch_report.get("runs") or []
        if isinstance(run, dict) and run.get("selection_status") == "payload_skipped_by_preflight"
    ]
    runs = [_run_entry(run, preflight_dir=preflight_dir, class_counter=class_counter) for run in skipped_runs]
    report_path = output_path or preflight_dir / DEFAULT_OUTPUT_NAME
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "batch_report_path": str(batch_path),
        "output_path": str(report_path),
        "summary": _summary(runs),
        "blocker_class_counts": dict(class_counter),
        "runs": runs,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--batch-report-path", type=Path, default=None)
    parser.add_argument("--output-path", type=Path, default=None)
    args = parser.parse_args(argv)

    report = build_skipped_payload_gap_report(
        preflight_dir=args.preflight_dir,
        batch_report_path=args.batch_report_path,
        output_path=args.output_path,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "summary": report["summary"],
                "blocker_class_counts": report["blocker_class_counts"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
