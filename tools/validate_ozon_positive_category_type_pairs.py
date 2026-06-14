"""Validate local positive Ozon category/type import-safety evidence."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.ozon_category_type_positive_evidence import validate_positive_category_type_pairs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, default=Path("data/ozon_metadata"))
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    report = validate_positive_category_type_pairs(
        input_path=args.input,
        cache_dir=args.cache_dir,
        output_path=args.output,
        write=args.write,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "accepted_count": report["accepted_count"],
                "rejected_count": report["rejected_count"],
                "local_metadata_write_performed": report["local_metadata_write_performed"],
                "safety_flags": report["safety_flags"],
                "rejected_pairs": report["rejected_pairs"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
