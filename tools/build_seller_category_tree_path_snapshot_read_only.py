"""Build a read-only Seller UI category tree path snapshot from captured artifacts."""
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
DEFAULT_OUTPUT_NAME = "seller_category_tree_path_snapshot_read_only.json"
FOCUS_TERMS = ("宠物", "狗", "собак", "живот", "pet")
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
    "clicked_finish_create": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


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


def _positive_int(value: Any) -> int | None:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _extract_positive_ids(data: Any) -> tuple[list[dict], list[dict]]:
    category_ids: list[dict] = []
    type_ids: list[dict] = []
    for path, value in _walk(data):
        normalized = path.lower().replace("_", "")
        parsed = _positive_int(value)
        if "descriptioncategoryid" in normalized:
            category_ids.append({"path": path, "value": value, "positive_integer": parsed is not None})
        if normalized.endswith("typeid") or ".typeid" in normalized:
            type_ids.append({"path": path, "value": value, "positive_integer": parsed is not None})
    return (
        [item for item in category_ids if item["positive_integer"]],
        [item for item in type_ids if item["positive_integer"]],
    )


def _text_lines(value: Any) -> list[str]:
    lines = [line.strip() for line in str(value or "").splitlines()]
    return [line for line in lines if line]


def _dedupe(items: list[dict], key: str) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for item in items:
        value = json.dumps(item.get(key), ensure_ascii=False, sort_keys=True)
        if value in seen:
            continue
        seen.add(value)
        result.append(item)
    return result


def _is_focus_path(path: list[str]) -> bool:
    haystack = " ".join(path).casefold()
    return any(term.casefold() in haystack for term in FOCUS_TERMS)


def _extract_tree_paths_from_items(items: list[dict], artifact_path: Path) -> tuple[list[dict], list[dict]]:
    roots: list[dict] = []
    paths: list[dict] = []
    child_texts: set[str] = set()
    parsed_items: list[tuple[dict, list[str]]] = []
    for item in items:
        if not isinstance(item, dict) or str(item.get("tag") or "").upper() != "LI":
            continue
        lines = _text_lines(item.get("text"))
        if not lines:
            continue
        parsed_items.append((item, lines))
        if len(lines) > 1:
            child_texts.update(line for line in lines[1:] if line != lines[0])

    for item, lines in parsed_items:
        parent = lines[0]
        if len(lines) == 1 and parent in child_texts:
            continue
        roots.append(
            {
                "text": parent,
                "source_file": str(artifact_path),
                "coordinates": {
                    "x": item.get("x"),
                    "y": item.get("y"),
                    "w": item.get("w"),
                    "h": item.get("h"),
                },
            }
        )
        if len(lines) < 2:
            continue
        for child in lines[1:]:
            if child == parent:
                continue
            paths.append(
                {
                    "path": [parent, child],
                    "source_file": str(artifact_path),
                    "source_tag": item.get("tag"),
                    "coordinates": {
                        "x": item.get("x"),
                        "y": item.get("y"),
                        "w": item.get("w"),
                        "h": item.get("h"),
                    },
                }
            )
    return _dedupe(roots, "text"), _dedupe(paths, "path")


def _artifact_items(data: Any) -> list[dict]:
    if not isinstance(data, dict):
        return []
    items: list[dict] = []
    for key in ("items_before", "items_after", "visible_items", "elements"):
        value = data.get(key)
        if isinstance(value, list):
            items.extend(item for item in value if isinstance(item, dict))
    return items


def _selected_category_values(data: Any, artifact_path: Path) -> list[dict]:
    values: list[dict] = []
    for path, value in _walk(data):
        normalized = path.lower().replace("_", "")
        if "categoryvalue" not in normalized:
            continue
        text = str(value or "").strip()
        if text:
            values.append({"path": path, "value": text, "source_file": str(artifact_path)})
    return values


def build_seller_category_tree_path_snapshot(
    run_id: str,
    preflight_dir: Path | str = DEFAULT_PREFLIGHT_DIR,
    output_path: Path | None = None,
) -> dict:
    """Write a local-only category tree path snapshot for one preflight run."""
    run_dir = Path(preflight_dir) / run_id
    if not run_dir.exists():
        raise FileNotFoundError(f"preflight run directory not found: {run_dir}")

    source_artifacts: list[dict] = []
    roots: list[dict] = []
    path_candidates: list[dict] = []
    selected_values: list[dict] = []
    category_ids: list[dict] = []
    type_ids: list[dict] = []

    for path in sorted(run_dir.glob("seller_category_selection*_read_only.json")):
        try:
            data = _load_json(path)
        except (OSError, json.JSONDecodeError) as exc:
            source_artifacts.append({"file": str(path), "loaded": False, "error": str(exc)})
            continue
        artifact_roots, artifact_paths = _extract_tree_paths_from_items(_artifact_items(data), path)
        positive_category_ids, positive_type_ids = _extract_positive_ids(data)
        roots.extend(artifact_roots)
        path_candidates.extend(artifact_paths)
        selected_values.extend(_selected_category_values(data, path))
        category_ids.extend({"source_file": str(path), **item} for item in positive_category_ids)
        type_ids.extend({"source_file": str(path), **item} for item in positive_type_ids)
        source_artifacts.append(
            {
                "file": str(path),
                "loaded": True,
                "root_count": len(artifact_roots),
                "path_candidate_count": len(artifact_paths),
            }
        )

    roots = _dedupe(roots, "text")
    path_candidates = _dedupe(path_candidates, "path")
    focus_paths = [item for item in path_candidates if _is_focus_path(item["path"])]
    report_path = output_path or run_dir / DEFAULT_OUTPUT_NAME
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "run_id": run_id,
        "output_path": str(report_path),
        "summary": {
            "source_artifact_count": len(source_artifacts),
            "visible_root_count": len(roots),
            "visible_path_candidate_count": len(path_candidates),
            "focus_path_candidate_count": len(focus_paths),
            "has_selected_category_value": bool(selected_values),
            "has_positive_description_category_id": bool(category_ids),
            "has_positive_type_id": bool(type_ids),
            "usable_positive_evidence_count": 0,
            "evidence_status": "tree_path_snapshot_only",
        },
        "source_artifacts": source_artifacts,
        "visible_roots": roots,
        "visible_path_candidates": path_candidates,
        "focus_path_candidates": focus_paths,
        "selected_category_values": selected_values,
        "positive_description_category_id_fields": category_ids,
        "positive_type_id_fields": type_ids,
        "required_evidence_still_missing": [
            "exact_description_category_id",
            "exact_type_id",
            "official_metadata_or_successful_import_proof",
        ],
        "next_action": "use_snapshot_for_family_level_manual_seller_ui_calibration",
        "local_mapping_write_performed": False,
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
    report = build_seller_category_tree_path_snapshot(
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
