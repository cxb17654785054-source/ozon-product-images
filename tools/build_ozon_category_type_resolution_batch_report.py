"""Build a read-only batch Ozon category/type resolution report for LP packages."""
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

from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR
from app.services.ozon_category_family_mapping import resolve_family_mapping
from tools.build_ozon_category_type_resolution_report import build_report

DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_OUTPUT_NAME = "category_type_resolution_batch_report_read_only.json"
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _compact_processed_run(run_id: str, report: dict) -> dict:
    return {
        "run_id": run_id,
        "selection_status": report.get("selection_status"),
        "recommended_candidate": report.get("recommended_candidate"),
        "blocking_reasons": report.get("blocking_reasons") or [],
        "payload_path": report.get("payload_path"),
        "report_path": report.get("output_path"),
        "full_tree_candidate_count": report.get("full_tree_candidate_count"),
        "scored_candidate_count": report.get("scored_candidate_count"),
        "passed_candidate_count": report.get("passed_candidate_count"),
    }


def _attach_family_mapping(compact_run: dict, family_mapping: dict) -> dict:
    compact_run["family_mapping_status"] = family_mapping.get("mapping_status")
    compact_run["family_key"] = family_mapping.get("family_key")
    compact_run["source_family"] = family_mapping.get("source_family")
    compact_run["family_recommended_mapping"] = family_mapping.get("recommended_mapping")
    compact_run["family_mapping_blocking_reasons"] = family_mapping.get("blocking_reasons") or []
    compact_run["family_mapping_review_item"] = family_mapping.get("review_item")
    return compact_run


def _compact_unprocessed_run(run_id: str, status: str, payload_path: Path, error: str | None = None) -> dict:
    result = {
        "run_id": run_id,
        "selection_status": status,
        "recommended_candidate": None,
        "blocking_reasons": [status],
        "payload_path": str(payload_path),
        "report_path": None,
    }
    if error:
        result["error"] = error
    return result


def _compact_payload_skipped_run(run_id: str, payload_path: Path, skipped_path: Path) -> dict:
    skipped: dict[str, Any] = {}
    try:
        loaded = json.loads(skipped_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            skipped = loaded
    except (OSError, json.JSONDecodeError) as exc:
        return _compact_unprocessed_run(run_id, "error", payload_path, error=str(exc))

    return {
        "run_id": run_id,
        "selection_status": "payload_skipped_by_preflight",
        "recommended_candidate": None,
        "blocking_reasons": ["payload_skipped_by_preflight"],
        "payload_path": str(payload_path),
        "payload_skipped_path": str(skipped_path),
        "payload_skipped_reason": skipped.get("reason"),
        "preflight_blockers": [str(item) for item in skipped.get("blockers") or []],
        "report_path": None,
    }


def _summarize(runs: list[dict]) -> dict:
    return {
        "run_count": len(runs),
        "processed_count": sum(1 for item in runs if item.get("selection_status") in {"recommended", "blocked"}),
        "recommended_count": sum(1 for item in runs if item.get("selection_status") == "recommended"),
        "blocked_count": sum(1 for item in runs if item.get("selection_status") == "blocked"),
        "auto_mapped_count": sum(1 for item in runs if item.get("family_mapping_status") == "auto_mapped"),
        "needs_review_count": sum(1 for item in runs if item.get("family_mapping_status") == "needs_review"),
        "mapping_blocked_count": sum(1 for item in runs if item.get("family_mapping_status") == "blocked"),
        "missing_payload_count": sum(1 for item in runs if item.get("selection_status") == "missing_payload"),
        "payload_skipped_count": sum(
            1 for item in runs if item.get("selection_status") == "payload_skipped_by_preflight"
        ),
        "error_count": sum(1 for item in runs if item.get("selection_status") == "error"),
    }


def _load_payload(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("payload.json must contain a JSON object")
    return payload


def _build_family_review_queue(runs: list[dict]) -> list[dict]:
    grouped: dict[str, dict] = {}
    for item in runs:
        review_item = item.get("family_mapping_review_item")
        family_key = item.get("family_key")
        if not isinstance(review_item, dict) or not family_key:
            continue
        group = grouped.setdefault(
            str(family_key),
            {
                "family_key": family_key,
                "source_family": review_item.get("source_family") or item.get("source_family") or family_key,
                "reason": review_item.get("reason"),
                "run_ids": [],
                "sample_payload_paths": [],
                "required_evidence": review_item.get("required_evidence") or [],
            },
        )
        group["run_ids"].append(item.get("run_id"))
        group["sample_payload_paths"].append(item.get("payload_path"))
    return [grouped[key] for key in sorted(grouped)]


def build_batch_report(
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    output_path: Path | None = None,
) -> dict:
    package_dirs = sorted(path for path in Path(preflight_dir).glob("LP-*") if path.is_dir())
    runs: list[dict[str, Any]] = []
    validation_cache: dict[tuple[int | None, int | None], dict] = {}

    for package_dir in package_dirs:
        run_id = package_dir.name
        payload_path = package_dir / "payload.json"
        if not payload_path.exists():
            skipped_path = package_dir / "payload_skipped.json"
            if skipped_path.exists():
                runs.append(_compact_payload_skipped_run(run_id, payload_path, skipped_path))
                continue
            runs.append(_compact_unprocessed_run(run_id, "missing_payload", payload_path))
            continue
        try:
            report = build_report(
                run_id=run_id,
                preflight_dir=Path(preflight_dir),
                cache_dir=cache_dir,
                validation_cache=validation_cache,
            )
            family_mapping = resolve_family_mapping(
                _load_payload(payload_path),
                cache_dir=cache_dir,
                validation_cache=validation_cache,
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            runs.append(_compact_unprocessed_run(run_id, "error", payload_path, error=str(exc)))
            continue
        runs.append(_attach_family_mapping(_compact_processed_run(run_id, report), family_mapping))

    report_path = output_path or Path(preflight_dir) / DEFAULT_OUTPUT_NAME
    batch_report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "preflight_dir": str(preflight_dir),
        "cache_dir": str(cache_dir),
        "output_path": str(report_path),
        "summary": _summarize(runs),
        "family_review_queue": _build_family_review_queue(runs),
        "runs": runs,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, batch_report)
    return batch_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--output-path", type=Path, default=None)
    args = parser.parse_args(argv)

    report = build_batch_report(
        preflight_dir=args.preflight_dir,
        cache_dir=args.cache_dir,
        output_path=args.output_path,
    )
    print(json.dumps({"success": True, "summary": report["summary"], "safety_flags": report["safety_flags"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
