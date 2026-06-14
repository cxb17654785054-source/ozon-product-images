"""Approve one local reusable Ozon product-family category/type mapping."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.ozon_category_family_mapping import approve_family_mapping


def _load_input(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("approval input must be a JSON object")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, default=Path("data/ozon_metadata"))
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    report = approve_family_mapping(
        _load_input(args.input),
        cache_dir=args.cache_dir,
        mapping_path=args.output,
        write=args.write,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "status": report["status"],
                "family_key": report.get("family_key"),
                "error_code": report.get("error_code"),
                "local_metadata_write_performed": report["local_metadata_write_performed"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
