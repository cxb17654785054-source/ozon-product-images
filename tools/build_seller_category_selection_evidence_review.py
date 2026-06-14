"""Review read-only Seller UI category-selection artifacts for import-safe evidence."""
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
DEFAULT_OUTPUT_NAME = "seller_category_selection_evidence_review_read_only.json"
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}
REQUIRED_EVIDENCE = [
    "exact_seller_ui_category_path",
    "exact_description_category_id",
    "exact_type_id",
    "official_metadata_or_successful_import_proof",
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _positive_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _walk(obj: Any, path: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            next_path = f"{path}.{key}" if path else str(key)
            items.append((next_path, value))
            items.extend(_walk(value, next_path))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            next_path = f"{path}[{index}]"
            items.append((next_path, value))
            items.extend(_walk(value, next_path))
    return items


def _extract_ids(data: Any) -> tuple[list[dict], list[dict]]:
    category_ids: list[dict] = []
    type_ids: list[dict] = []
    for path, value in _walk(data):
        normalized = path.lower().replace("_", "")
        if "descriptioncategoryid" in normalized:
            parsed = _positive_int(value)
            category_ids.append({"path": path, "value": value, "positive_integer": parsed is not None})
        if normalized.endswith("typeid") or ".typeid" in normalized:
            parsed = _positive_int(value)
            type_ids.append({"path": path, "value": value, "positive_integer": parsed is not None})
    return category_ids, type_ids


def _extract_non_empty_strings(data: Any, suffixes: tuple[str, ...]) -> list[dict]:
    hits: list[dict] = []
    for path, value in _walk(data):
        lower_path = path.lower()
        if not any(lower_path.endswith(suffix) or suffix in lower_path for suffix in suffixes):
            continue
        if isinstance(value, str) and value.strip():
            hits.append({"path": path, "value": value.strip()})
    return hits


def _review_artifact(path: Path) -> dict:
    data = _load_json(path)
    category_ids, type_ids = _extract_ids(data)
    category_values = _extract_non_empty_strings(data, ("categoryvalue", "category_value"))
    path_values = _extract_non_empty_strings(data, ("seller_ui_category_path", "categorypath", "category_path"))
    network_count = data.get("network_record_count") if isinstance(data, dict) else None
    network_records = data.get("network_records") if isinstance(data, dict) else None
    if isinstance(network_records, list):
        network_count = len(network_records)

    return {
        "file": str(path),
        "loaded": True,
        "network_record_count": int(network_count or 0),
        "positive_description_category_id_fields": [
            item for item in category_ids if item["positive_integer"]
        ],
        "positive_type_id_fields": [item for item in type_ids if item["positive_integer"]],
        "non_empty_category_values": category_values,
        "seller_ui_category_path_values": path_values,
    }


def build_seller_category_selection_evidence_review(
    run_id: str,
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    output_path: Path | None = None,
) -> dict:
    """Write a local-only review of Seller UI evidence files for one preflight run."""
    run_dir = Path(preflight_dir) / run_id
    if not run_dir.exists():
        raise FileNotFoundError(f"preflight run directory not found: {run_dir}")

    artifacts = []
    for path in sorted(run_dir.glob("seller_category_selection*_read_only.json")):
        try:
            artifacts.append(_review_artifact(path))
        except (OSError, json.JSONDecodeError) as exc:
            artifacts.append({"file": str(path), "loaded": False, "error": str(exc)})

    total_network_records = sum(item.get("network_record_count", 0) for item in artifacts if item.get("loaded"))
    has_positive_category_id = any(item.get("positive_description_category_id_fields") for item in artifacts)
    has_positive_type_id = any(item.get("positive_type_id_fields") for item in artifacts)
    has_non_empty_category_value = any(item.get("non_empty_category_values") for item in artifacts)
    has_exact_path = any(item.get("seller_ui_category_path_values") for item in artifacts)
    usable = has_positive_category_id and has_positive_type_id and (has_exact_path or total_network_records > 0)
    report_path = output_path or run_dir / DEFAULT_OUTPUT_NAME
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "run_id": run_id,
        "output_path": str(report_path),
        "artifact_count": len(artifacts),
        "summary": {
            "total_network_record_count": total_network_records,
            "has_positive_description_category_id": has_positive_category_id,
            "has_positive_type_id": has_positive_type_id,
            "has_non_empty_category_value": has_non_empty_category_value,
            "has_exact_seller_ui_category_path": has_exact_path,
            "usable_positive_evidence_count": 1 if usable else 0,
            "evidence_status": "usable_positive_evidence_found" if usable else "insufficient_seller_ui_evidence",
        },
        "artifacts": artifacts,
        "required_evidence_still_missing": [] if usable else list(REQUIRED_EVIDENCE),
        "next_action": "validate_positive_category_type_pair_input" if usable else "collect_manual_seller_ui_exact_path",
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--output-path", type=Path, default=None)
    args = parser.parse_args(argv)
    report = build_seller_category_selection_evidence_review(
        run_id=args.run_id,
        preflight_dir=args.preflight_dir,
        output_path=args.output_path,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "run_id": report["run_id"],
                "summary": report["summary"],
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
