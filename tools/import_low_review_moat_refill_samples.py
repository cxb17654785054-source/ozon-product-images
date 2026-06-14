# -*- coding: utf-8 -*-
"""Import validated low-review-moat refill samples and re-run DB-only acceptance."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.low_review_moat_refill_validation import validate_low_review_moat_refill_package  # noqa: E402
from app.services.operator_acceptance import write_operator_acceptance_artifacts  # noqa: E402
from tools.persist_public_ozon_review_evidence import persist_from_payload_file  # noqa: E402
from tools.run_operator_acceptance import DEFAULT_JSON_INPUTS, load_acceptance_products  # noqa: E402

DEFAULT_PACKAGE_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "low_review_moat_refill_package.json"
)


def _write_json(path: Path | None, payload: dict[str, Any]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


async def _import_ready_items(items: list[dict[str, Any]], *, dry_run: bool) -> list[dict[str, Any]]:
    results = []
    for item in items:
        result = await persist_from_payload_file(
            product_id=int(item["product_id"]),
            payload_path=Path(str(item["sample_path"])),
            min_sample_size=int(item["required_public_review_sample_size"]),
            dry_run=dry_run,
        )
        results.append(
            {
                "product_id": item["product_id"],
                "sample_path": item["sample_path"],
                "success": bool(result.get("success")),
                "updated": bool(result.get("updated", False)),
                "dry_run": bool(result.get("dry_run", dry_run)),
                "evidence_sha256": result.get("evidence_sha256"),
                "idempotent_replay": bool(result.get("idempotent_replay", False)),
            }
        )
    return results


def _run_db_only_acceptance(output_dir: Path, *, limit: int) -> dict[str, Any]:
    products = load_acceptance_products(
        PROJECT_ROOT / "data" / "ozon.db",
        DEFAULT_JSON_INPUTS,
        limit,
        include_json_fallback=False,
    )
    report = write_operator_acceptance_artifacts(products[:limit], output_dir)
    return {
        "output_dir": str(output_dir),
        "pass": report["pass"],
        "sample_count": report["sample_count"],
        "global_blockers": report["global_blockers"],
        "ready_for_guarded_dry_run_count": report["ready_for_guarded_dry_run_count"],
        "highest_confidence_product_id": report["highest_confidence_product_id"],
        "evidence_override_applied_count": report["evidence_override_applied_count"],
        "include_json_fallback": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate, import, and recheck low-review-moat refill public review samples."
    )
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE_PATH)
    parser.add_argument("--validation-output", type=Path, default=None)
    parser.add_argument("--import-output", type=Path, default=None)
    parser.add_argument("--acceptance-output-dir", type=Path, default=None)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=12)
    args = parser.parse_args(argv)

    package = json.loads(args.package.read_text(encoding="utf-8"))
    if isinstance(package, dict) and not package.get("package_path"):
        package["package_path"] = str(args.package)
    validation_report = validate_low_review_moat_refill_package(package)
    _write_json(args.validation_output, validation_report)

    if not validation_report["all_ready_for_import"] and not args.allow_partial:
        result = {
            "success": False,
            "stage": "validation",
            "message": "all sample files must be import-ready before batch import",
            "validation": validation_report,
            "read_only": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        }
        _write_json(args.import_output, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    ready_items = [item for item in validation_report["items"] if item["status"] == "import_ready"]
    import_results = asyncio.run(_import_ready_items(ready_items, dry_run=args.dry_run))
    acceptance = None
    if not args.dry_run:
        output_dir = args.acceptance_output_dir or (
            PROJECT_ROOT
            / "data"
            / "operator_acceptance"
            / datetime.now(UTC).strftime("LOW_REVIEW_MOAT_REFILL_IMPORTED_%Y%m%d%H%M%S")
        )
        acceptance = _run_db_only_acceptance(output_dir, limit=args.limit)

    result = {
        "success": True,
        "stage": "dry_run" if args.dry_run else "imported_and_rechecked",
        "dry_run": args.dry_run,
        "imported_count": len(import_results),
        "import_results": import_results,
        "validation": validation_report,
        "acceptance": acceptance,
        "read_only": args.dry_run,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
    }
    _write_json(args.import_output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
