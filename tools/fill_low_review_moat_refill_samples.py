# -*- coding: utf-8 -*-
"""Fill low-review-moat refill sample files from pasted public Ozon evidence."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.low_review_moat_refill_validation import validate_low_review_moat_refill_package  # noqa: E402

DEFAULT_PACKAGE_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "low_review_moat_refill_package.json"
)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _resolve_sample_path(path_value: object, base_dir: Path) -> Path:
    path = Path(str(path_value or ""))
    if path.is_absolute():
        return path
    if path.exists():
        return path
    return base_dir / path.name


def _load_input(path: Path) -> tuple[dict[int, list[dict[str, Any]]], str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("input payload must be a JSON object")
    raw_samples = payload.get("samples_by_product_id")
    if not isinstance(raw_samples, dict):
        raise ValueError("input payload must contain samples_by_product_id object")
    samples_by_product_id: dict[int, list[dict[str, Any]]] = {}
    for raw_product_id, samples in raw_samples.items():
        product_id = int(raw_product_id)
        if not isinstance(samples, list):
            raise ValueError(f"samples for product_id {product_id} must be a list")
        samples_by_product_id[product_id] = samples
    scraped_at = str(payload.get("scraped_at") or datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"))
    return samples_by_product_id, scraped_at


def _package_items_by_product_id(package: dict[str, Any]) -> dict[int, dict[str, Any]]:
    items: dict[int, dict[str, Any]] = {}
    for item in package.get("collection_list") or []:
        if isinstance(item, dict) and isinstance(item.get("product_id"), int):
            items[int(item["product_id"])] = item
    return items


def _build_sample_payload(samples: list[dict[str, Any]], scraped_at: str) -> dict[str, Any]:
    return {
        "scraped_at": scraped_at,
        "samples": samples,
    }


def _validate_with_overrides(
    package: dict[str, Any],
    package_path: Path,
    samples_by_product_id: dict[int, list[dict[str, Any]]],
    scraped_at: str,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="low_review_refill_") as tmp_dir:
        tmp_base = Path(tmp_dir)
        tmp_package = json.loads(json.dumps(package, ensure_ascii=False))
        tmp_package_path = tmp_base / package_path.name
        tmp_package["package_path"] = str(tmp_package_path)
        for item in tmp_package.get("collection_list") or []:
            if not isinstance(item, dict) or not isinstance(item.get("product_id"), int):
                continue
            product_id = int(item["product_id"])
            source_path = _resolve_sample_path(item.get("sample_template_path"), package_path.parent)
            target_path = tmp_base / source_path.name
            if product_id in samples_by_product_id:
                _write_json(target_path, _build_sample_payload(samples_by_product_id[product_id], scraped_at))
            elif source_path.exists():
                shutil.copyfile(source_path, target_path)
            item["sample_template_path"] = str(target_path)
        _write_json(tmp_package_path, tmp_package)
        return validate_low_review_moat_refill_package(tmp_package)


def fill_refill_samples(
    *,
    package_path: Path,
    input_path: Path,
    write: bool,
) -> dict[str, Any]:
    package = json.loads(package_path.read_text(encoding="utf-8"))
    if isinstance(package, dict) and not package.get("package_path"):
        package["package_path"] = str(package_path)
    samples_by_product_id, scraped_at = _load_input(input_path)
    items_by_product_id = _package_items_by_product_id(package)
    errors = [
        {
            "code": "REFILL_SAMPLE_PRODUCT_NOT_IN_PACKAGE",
            "message": f"product_id {product_id} is not present in refill package",
            "product_id": product_id,
        }
        for product_id in sorted(samples_by_product_id)
        if product_id not in items_by_product_id
    ]
    if errors:
        return {
            "success": False,
            "dry_run": not write,
            "write_performed": False,
            "errors": errors,
            "read_only": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        }

    if write:
        for product_id, samples in samples_by_product_id.items():
            item = items_by_product_id[product_id]
            sample_path = _resolve_sample_path(item.get("sample_template_path"), package_path.parent)
            _write_json(sample_path, _build_sample_payload(samples, scraped_at))
        validation = validate_low_review_moat_refill_package(package)
    else:
        validation = _validate_with_overrides(package, package_path, samples_by_product_id, scraped_at)

    return {
        "success": True,
        "dry_run": not write,
        "write_performed": bool(write),
        "updated_product_ids": sorted(samples_by_product_id),
        "ready_for_import_count": validation["ready_for_import_count"],
        "blocked_count": validation["blocked_count"],
        "all_ready_for_import": validation["all_ready_for_import"],
        "validation": validation,
        "read_only": not write,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fill low-review-moat refill sample JSON files from pasted evidence.")
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE_PATH)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    try:
        result = fill_refill_samples(package_path=args.package, input_path=args.input, write=args.write)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        result = {
            "success": False,
            "dry_run": not args.write,
            "write_performed": False,
            "errors": [{"code": "REFILL_SAMPLE_INPUT_INVALID", "message": str(exc)}],
            "read_only": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("success") else 2


if __name__ == "__main__":
    raise SystemExit(main())
