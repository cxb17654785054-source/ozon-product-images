"""Build a read-only Ozon category/type AI Top-K hard-gate report."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.ozon_category_ai_selector import select_category_type_from_ai_topk
from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR

DEFAULT_RUN_ID = "LP-7-20260603121221"
DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")


def _load_json(path: Path) -> Any:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def build_report(
    run_id: str = DEFAULT_RUN_ID,
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    ai_topk_path: Path | None = None,
    output_path: Path | None = None,
) -> dict:
    package_dir = preflight_dir / run_id
    payload_path = package_dir / "payload.json"
    payload = _load_json(payload_path)
    topk_path = ai_topk_path or package_dir / "category_ai_topk.json"
    ai_topk = _load_json(topk_path)
    if not isinstance(ai_topk, list):
        raise ValueError("AI Top-K file must contain a JSON array")

    report = select_category_type_from_ai_topk(
        product_payload=payload if isinstance(payload, dict) else {},
        ai_topk=ai_topk,
        cache_dir=cache_dir,
    )
    report["run_id"] = run_id
    report["payload_path"] = str(payload_path)
    report["ai_topk_path"] = str(topk_path)
    report["output_path"] = str(output_path or package_dir / "category_ai_selection_report_read_only.json")

    _write_json_atomic(Path(report["output_path"]), report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--ai-topk-path", type=Path, default=None)
    parser.add_argument("--output-path", type=Path, default=None)
    args = parser.parse_args(argv)

    report = build_report(
        run_id=args.run_id,
        preflight_dir=args.preflight_dir,
        cache_dir=args.cache_dir,
        ai_topk_path=args.ai_topk_path,
        output_path=args.output_path,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "selection_status": report["selection_status"],
                "recommended_candidate": report["recommended_candidate"],
                "full_tree_flattened_count": report["full_tree_flattened_count"],
                "ai_candidate_count": report["ai_candidate_count"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
