# -*- coding: utf-8 -*-
"""Build an auditable high-quality listing closed-loop report."""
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

FORBIDDEN_PAYLOAD_KEYS = {"stock", "stocks", "warehouse", "warehouse_id"}
WRITE_FLAGS = (
    "ozon_write_performed",
    "price_write_performed",
    "stock_write_performed",
    "warehouse_write_performed",
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _payload_contains_forbidden_keys(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, nested in value.items():
            if key in FORBIDDEN_PAYLOAD_KEYS:
                found.append(key)
            found.extend(_payload_contains_forbidden_keys(nested))
    elif isinstance(value, list):
        for item in value:
            found.extend(_payload_contains_forbidden_keys(item))
    return sorted(set(found))


def _flag_ok(*reports: dict[str, Any], flag: str) -> bool:
    values = [report.get(flag) for report in reports if flag in report]
    return bool(values) and all(value is False for value in values)


def build_high_quality_listing_loop_report(
    run_id: str,
    preflight_dir: str | Path = PROJECT_ROOT / "data" / "listing_preflight",
    acceptance_report: str | Path | None = None,
    output: str | Path | None = None,
) -> dict[str, Any]:
    package_dir = Path(preflight_dir) / run_id
    preflight_report = _read_json(package_dir / "preflight_report.json")
    operational_package = _read_json(package_dir / "operational_package.json")
    payload = _read_json(package_dir / "payload.json")
    dry_run = _read_json(package_dir / "guarded_submit_dry_run.json")
    acceptance = _read_json(Path(acceptance_report)) if acceptance_report else {}

    optimization = preflight_report.get("operational_optimization", {})
    keyword_plan = optimization.get("keyword_plan", {})
    title_quality = optimization.get("title_quality", {})
    attribute_package = optimization.get("attribute_package", {})
    image_plan = optimization.get("image_plan", {})
    recommendation_evidence = optimization.get("recommendation_evidence", {})
    forbidden_payload_keys = _payload_contains_forbidden_keys(payload)

    recommendation_signal = {
        "passed": (
            recommendation_evidence.get("recommendation") == "recommend"
            and preflight_report.get("ready_for_high_quality_submit") is True
            and dry_run.get("success") is True
        ),
        "recommendation": recommendation_evidence.get("recommendation"),
        "top_recommend_reasons": recommendation_evidence.get("top_recommend_reasons", []),
        "next_operator_action": recommendation_evidence.get("next_operator_action"),
    }
    click_signal = {
        "passed": (
            keyword_plan.get("search_volume_backed") is True
            and title_quality.get("passed") is True
            and title_quality.get("primary_keyword_at_front") is True
            and bool(image_plan.get("hero_image", {}).get("prompt"))
            and bool(image_plan.get("hero_image", {}).get("overlay_text_terms"))
        ),
        "primary_keyword": keyword_plan.get("primary_keyword"),
        "primary_keyword_source": keyword_plan.get("primary_keyword_source"),
        "search_volume_evidence_source": keyword_plan.get("search_volume_evidence_source"),
        "hero_image": image_plan.get("hero_image", {}),
    }
    conversion_signal = {
        "passed": (
            attribute_package.get("professional_completeness_percent") == 100
            and optimization.get("listing_fact_package", {}).get("passed") is True
            and len(image_plan.get("detail_images", [])) >= 4
            and optimization.get("content_keyword_alignment", {}).get("passed") is True
        ),
        "attribute_completeness_percent": attribute_package.get("professional_completeness_percent"),
        "listing_fact_package": optimization.get("listing_fact_package", {}),
        "detail_images": image_plan.get("detail_images", []),
        "content_keyword_alignment": optimization.get("content_keyword_alignment", {}),
    }
    safety = {
        "passed": (
            not forbidden_payload_keys
            and all(_flag_ok(preflight_report, dry_run, flag=flag) for flag in WRITE_FLAGS)
            and dry_run.get("no_stock_mutation") is True
        ),
        "forbidden_payload_keys": forbidden_payload_keys,
        "write_flags": {flag: [preflight_report.get(flag), dry_run.get(flag)] for flag in WRITE_FLAGS},
        "no_stock_mutation": dry_run.get("no_stock_mutation"),
    }
    acceptance_signal = {
        "passed": not acceptance or (
            acceptance.get("pass") is True
            and acceptance.get("ready_for_guarded_dry_run_count", 0) >= 1
            and acceptance.get("highest_confidence_product_id") == preflight_report.get("product_id")
        ),
        "acceptance_report_path": str(acceptance_report) if acceptance_report else None,
        "pass": acceptance.get("pass"),
        "ready_for_guarded_dry_run_count": acceptance.get("ready_for_guarded_dry_run_count"),
        "highest_confidence_product_id": acceptance.get("highest_confidence_product_id"),
    }

    checks = {
        "recommendation": recommendation_signal,
        "click": click_signal,
        "conversion": conversion_signal,
        "safety": safety,
        "acceptance": acceptance_signal,
    }
    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "run_id": run_id,
        "product_id": preflight_report.get("product_id"),
        "score": preflight_report.get("score"),
        "quality_level": preflight_report.get("quality_level"),
        "ready_for_guarded_dry_run": dry_run.get("success") is True,
        "closed_loop_passed": all(check["passed"] for check in checks.values()),
        "checks": checks,
        "artifact_paths": {
            "package_dir": str(package_dir),
            "preflight_report": str(package_dir / "preflight_report.json"),
            "operational_package": str(package_dir / "operational_package.json"),
            "payload": str(package_dir / "payload.json"),
            "guarded_submit_dry_run": str(package_dir / "guarded_submit_dry_run.json"),
        },
        "operational_package_version": operational_package.get("package_version"),
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
    }
    if output:
        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["report_path"] = str(output_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build high-quality listing closed-loop report.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--preflight-dir", type=Path, default=PROJECT_ROOT / "data" / "listing_preflight")
    parser.add_argument("--acceptance-report", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    report = build_high_quality_listing_loop_report(
        run_id=args.run_id,
        preflight_dir=args.preflight_dir,
        acceptance_report=args.acceptance_report,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["closed_loop_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
