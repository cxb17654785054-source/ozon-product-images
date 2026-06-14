"""Build local positive category/type evidence input from a filled workbook."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DEFAULT_WORKBOOK_PATH = Path("data/listing_preflight/category_type_positive_evidence_workbook_read_only.csv")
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


def _load_rows(workbook_path: Path) -> list[dict]:
    if workbook_path.suffix.lower() == ".csv":
        with workbook_path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]
    data = _load_json(workbook_path, default={})
    rows = data.get("rows") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("workbook JSON must contain a rows list")
    return [row for row in rows if isinstance(row, dict)]


def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _is_iso_datetime(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _split_path(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(part).strip() for part in value if str(part).strip()]
    text = str(value or "").strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"\s*(?:\||>|/|→)\s*", text) if part.strip()]


def _row_has_any_collection(row: dict) -> bool:
    return any(
        str(row.get(field) or "").strip()
        for field in (
            "collected_description_category_id",
            "collected_type_id",
            "collected_seller_ui_category_path",
            "evidence_source",
            "checked_at",
        )
    )


def _error(row: dict, error_code: str) -> dict:
    return {
        "row_id": row.get("row_id"),
        "description_category_id": row.get("collected_description_category_id"),
        "type_id": row.get("collected_type_id"),
        "error_code": error_code,
    }


def _pair_from_row(row: dict, rejected_keys: set[tuple[int, int]]) -> tuple[dict | None, list[dict]]:
    errors: list[dict] = []
    category_id = _positive_int(row.get("collected_description_category_id"))
    type_id = _positive_int(row.get("collected_type_id"))
    if category_id is None or type_id is None:
        errors.append(_error(row, "collected_category_type_ids_must_be_positive"))

    seller_ui_path = _split_path(row.get("collected_seller_ui_category_path"))
    if not seller_ui_path:
        errors.append(_error(row, "collected_seller_ui_category_path_required"))

    evidence_source = str(row.get("evidence_source") or "").strip()
    if not evidence_source:
        errors.append(_error(row, "collected_evidence_source_required"))

    checked_at = str(row.get("checked_at") or "").strip()
    if not _is_iso_datetime(checked_at):
        errors.append(_error(row, "collected_checked_at_must_be_iso_datetime"))

    if category_id is not None and type_id is not None and (category_id, type_id) in rejected_keys:
        errors.append(_error(row, "collected_pair_rejected_by_ozon_import"))

    current_pair = _pair_key(row.get("current_description_category_id"), row.get("current_type_id"))
    if (
        _truthy(row.get("must_not_record_current_pair"))
        and current_pair is not None
        and category_id is not None
        and type_id is not None
        and current_pair == (category_id, type_id)
    ):
        errors.append(_error(row, "collected_pair_matches_must_not_record_current_pair"))

    if errors:
        return None, errors

    return (
        {
            "description_category_id": category_id,
            "type_id": type_id,
            "seller_ui_category_path": seller_ui_path,
            "evidence_source": evidence_source,
            "checked_at": checked_at,
            "source": "seller_ui_workbook",
            "workbook_row_id": str(row.get("row_id") or "").strip(),
        },
        [],
    )


def _existing_pairs(output_path: Path) -> list[dict]:
    data = _load_json(output_path, default={})
    pairs = data.get("pairs") if isinstance(data, dict) else None
    return [pair for pair in pairs if isinstance(pair, dict)] if isinstance(pairs, list) else []


def build_positive_pairs_input_from_workbook(
    workbook_path: Path | str = DEFAULT_WORKBOOK_PATH,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    output_path: Path | str = DEFAULT_OUTPUT_PATH,
    write: bool = False,
) -> dict:
    """Convert filled workbook rows into the local validator input file.

    This only writes local metadata input when ``write`` is true. It never calls Ozon or any price, stock, warehouse,
    or batch endpoint.
    """
    workbook_path = Path(workbook_path)
    cache_dir = Path(cache_dir)
    output_path = Path(output_path)
    rows = _load_rows(workbook_path)
    rejected_keys = _load_pair_keys(cache_dir / DEFAULT_REJECTED_PAIRS_NAME)
    existing_pairs = _existing_pairs(output_path)
    existing_keys = {
        key for key in (_pair_key(pair.get("description_category_id"), pair.get("type_id")) for pair in existing_pairs) if key
    }

    new_pairs: list[dict] = []
    errors: list[dict] = []
    skipped_empty_rows = 0
    skipped_duplicate_pairs = 0
    seen_new_keys: set[tuple[int, int]] = set()

    for row in rows:
        if not _row_has_any_collection(row):
            skipped_empty_rows += 1
            continue
        pair, row_errors = _pair_from_row(row, rejected_keys)
        if row_errors:
            errors.extend(row_errors)
            continue
        assert pair is not None
        key = (pair["description_category_id"], pair["type_id"])
        if key in existing_keys or key in seen_new_keys:
            skipped_duplicate_pairs += 1
            continue
        seen_new_keys.add(key)
        new_pairs.append(pair)

    success = bool(new_pairs) and not errors
    local_write = False
    normalized = {
        "source": "seller_ui_workbook",
        "generated_from_workbook": str(workbook_path),
        "rules": [
            "Do not add AI-invented category or type ids.",
            "Do not add pairs listed in rejected_category_type_pairs.json.",
            "Validate this file with validate_ozon_positive_category_type_pairs.py --write before resolver use.",
        ],
        "pairs": existing_pairs + new_pairs,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    if write and success:
        _write_json_atomic(output_path, normalized)
        local_write = True

    return {
        "success": success,
        "read_only": not write,
        "workbook_path": str(workbook_path),
        "output_path": str(output_path),
        "existing_pair_count": len(existing_pairs),
        "new_pair_count": len(new_pairs),
        "skipped_empty_row_count": skipped_empty_rows,
        "skipped_duplicate_pair_count": skipped_duplicate_pairs,
        "error_count": len(errors),
        "errors": errors,
        "local_metadata_input_write_performed": local_write,
        "safety_flags": dict(SAFETY_FLAGS),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK_PATH)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    report = build_positive_pairs_input_from_workbook(
        workbook_path=args.workbook,
        cache_dir=args.cache_dir,
        output_path=args.output,
        write=args.write,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "new_pair_count": report["new_pair_count"],
                "skipped_empty_row_count": report["skipped_empty_row_count"],
                "skipped_duplicate_pair_count": report["skipped_duplicate_pair_count"],
                "error_count": report["error_count"],
                "local_metadata_input_write_performed": report["local_metadata_input_write_performed"],
                "safety_flags": report["safety_flags"],
                "errors": report["errors"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
