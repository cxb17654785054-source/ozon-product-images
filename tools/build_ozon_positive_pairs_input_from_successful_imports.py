"""Build local positive category/type evidence input from successful import artifacts."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_CACHE_DIR = Path("data/ozon_metadata")
DEFAULT_OUTPUT_PATH = Path("data/ozon_metadata/positive_category_type_pairs_input.json")
DEFAULT_REJECTED_PAIRS_NAME = "rejected_category_type_pairs.json"
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}


def _load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _positive_int(value: Any) -> int | None:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _pair_key(category_id: Any, type_id: Any) -> tuple[int, int] | None:
    parsed_category_id = _positive_int(category_id)
    parsed_type_id = _positive_int(type_id)
    if parsed_category_id is None or parsed_type_id is None:
        return None
    return parsed_category_id, parsed_type_id


def _load_pair_keys(path: Path) -> set[tuple[int, int]]:
    data = _load_json(path, default={})
    pairs = data.get("pairs") if isinstance(data, dict) else None
    if not isinstance(pairs, list):
        return set()
    keys: set[tuple[int, int]] = set()
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        key = _pair_key(pair.get("description_category_id"), pair.get("type_id"))
        if key:
            keys.add(key)
    return keys


def _existing_pairs(output_path: Path) -> list[dict]:
    data = _load_json(output_path, default={})
    pairs = data.get("pairs") if isinstance(data, dict) else None
    return [pair for pair in pairs if isinstance(pair, dict)] if isinstance(pairs, list) else []


def _extract_items(import_status: Any) -> list[dict]:
    result = import_status.get("status_result", import_status) if isinstance(import_status, dict) else {}
    result = result.get("result", result) if isinstance(result, dict) else {}
    items = result.get("items") if isinstance(result, dict) else None
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _is_iso_datetime(value: str) -> bool:
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _find_matching_import_item(items: list[dict], offer_id: str) -> dict | None:
    for item in items:
        if str(item.get("offer_id") or "").strip() == offer_id:
            return item
    return None


def build_positive_pairs_input_from_successful_imports(
    preflight_dir: Path | str = DEFAULT_PREFLIGHT_DIR,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    output_path: Path | str = DEFAULT_OUTPUT_PATH,
    checked_at: str | None = None,
    write: bool = False,
) -> dict:
    """Merge error-free successful import category/type pairs into local validator input.

    This scans local artifacts only. It never calls Ozon or any price, stock, warehouse, or batch endpoint.
    """
    preflight_dir = Path(preflight_dir)
    cache_dir = Path(cache_dir)
    output_path = Path(output_path)
    checked_at = checked_at or _utc_now_iso()
    if not _is_iso_datetime(checked_at):
        raise ValueError("checked_at must be an ISO datetime")

    rejected_keys = _load_pair_keys(cache_dir / DEFAULT_REJECTED_PAIRS_NAME)
    existing_pairs = _existing_pairs(output_path)
    existing_keys = {
        key for key in (_pair_key(pair.get("description_category_id"), pair.get("type_id")) for pair in existing_pairs) if key
    }

    new_pairs: list[dict] = []
    seen_new_keys: set[tuple[int, int]] = set()
    scanned_import_status_count = 0
    skipped_missing_payload_count = 0
    skipped_import_with_errors_count = 0
    skipped_not_imported_count = 0
    skipped_rejected_pair_count = 0
    skipped_duplicate_pair_count = 0
    skipped_invalid_payload_count = 0

    for status_path in sorted(preflight_dir.glob("LP-*/guarded_submit_import_status.json")):
        scanned_import_status_count += 1
        run_dir = status_path.parent
        payload_path = run_dir / "payload.json"
        if not payload_path.exists():
            skipped_missing_payload_count += 1
            continue
        payload = _load_json(payload_path, default={})
        import_status = _load_json(status_path, default={})
        if not isinstance(payload, dict):
            skipped_invalid_payload_count += 1
            continue
        offer_id = str(payload.get("offer_id") or "").strip()
        key = _pair_key(payload.get("description_category_id"), payload.get("type_id"))
        if not offer_id or key is None:
            skipped_invalid_payload_count += 1
            continue
        item = _find_matching_import_item(_extract_items(import_status), offer_id)
        if not item or str(item.get("status") or "").strip() != "imported":
            skipped_not_imported_count += 1
            continue
        if item.get("errors"):
            skipped_import_with_errors_count += 1
            continue
        if key in rejected_keys:
            skipped_rejected_pair_count += 1
            continue
        if key in existing_keys or key in seen_new_keys:
            skipped_duplicate_pair_count += 1
            continue
        seen_new_keys.add(key)
        new_pairs.append(
            {
                "description_category_id": key[0],
                "type_id": key[1],
                "evidence_source": "successful_import",
                "checked_at": checked_at,
                "source": "successful_import_artifact_scan",
                "run_id": run_dir.name,
                "offer_id": offer_id,
                "item_status": "imported",
                "import_status_path": str(status_path),
                "payload_path": str(payload_path),
            }
        )

    success = (bool(existing_pairs) or bool(new_pairs)) and skipped_rejected_pair_count == 0
    local_write = False
    normalized = {
        "source": "successful_import_artifact_scan",
        "generated_from_preflight_dir": str(preflight_dir),
        "rules": [
            "Do not add AI-invented category or type ids.",
            "Only import artifacts with status=imported and errors=[] are accepted.",
            "Do not add pairs listed in rejected_category_type_pairs.json.",
            "Validate this file with validate_ozon_positive_category_type_pairs.py --write before resolver use.",
        ],
        "pairs": existing_pairs + new_pairs,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    if write and success and new_pairs:
        _write_json_atomic(output_path, normalized)
        local_write = True

    return {
        "success": success,
        "read_only": not write,
        "preflight_dir": str(preflight_dir),
        "output_path": str(output_path),
        "existing_pair_count": len(existing_pairs),
        "new_pair_count": len(new_pairs),
        "scanned_import_status_count": scanned_import_status_count,
        "skipped_missing_payload_count": skipped_missing_payload_count,
        "skipped_import_with_errors_count": skipped_import_with_errors_count,
        "skipped_not_imported_count": skipped_not_imported_count,
        "skipped_rejected_pair_count": skipped_rejected_pair_count,
        "skipped_duplicate_pair_count": skipped_duplicate_pair_count,
        "skipped_invalid_payload_count": skipped_invalid_payload_count,
        "local_metadata_input_write_performed": local_write,
        "safety_flags": dict(SAFETY_FLAGS),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--checked-at", default=None)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    report = build_positive_pairs_input_from_successful_imports(
        preflight_dir=args.preflight_dir,
        cache_dir=args.cache_dir,
        output_path=args.output,
        checked_at=args.checked_at,
        write=args.write,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "new_pair_count": report["new_pair_count"],
                "scanned_import_status_count": report["scanned_import_status_count"],
                "skipped_import_with_errors_count": report["skipped_import_with_errors_count"],
                "skipped_rejected_pair_count": report["skipped_rejected_pair_count"],
                "skipped_duplicate_pair_count": report["skipped_duplicate_pair_count"],
                "local_metadata_input_write_performed": report["local_metadata_input_write_performed"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
