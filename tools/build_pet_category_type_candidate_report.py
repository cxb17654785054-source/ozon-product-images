"""Build a read-only Ozon pet category/type candidate report for LP-7."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR, OzonCategoryMetadataCache

PET_ROOT_CATEGORY_ID = 17027487
DEFAULT_RUN_ID = "LP-7-20260603121221"
DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
SEMANTIC_TERMS = (
    "игрушка",
    "игровой",
    "тоннель",
    "дрессиров",
    "собак",
    "животн",
)
PLAY_COMPLEX_TERMS = ("комплекс", "когтет", "домик", "лежанк", "площадк", "дерев", "многоуров")
TUNNEL_TERMS = ("тоннель",)
TRAINING_TERMS = ("дрессиров", "трениров")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _semantic_flags(candidate: dict) -> list[str]:
    text = " ".join(
        [
            str(candidate.get("type_name") or ""),
            " ".join(str(item) for item in candidate.get("category_path") or []),
        ]
    ).lower()
    flags = [f"term:{term}" for term in SEMANTIC_TERMS if term in text]
    if candidate.get("description_category_id") == 17028973:
        flags.append("blocked:children_toys_category")
    validation = candidate.get("category_type_validation") or {}
    if validation.get("error_code") == "category_type_pair_rejected_by_ozon_import":
        flags.append("blocked:ozon_import_rejected_pair")
    if validation.get("pair_safe_for_import") is False:
        flags.append("blocked:category_id_inherited_from_parent_node")
    return flags


def _product_fact_profile(payload: dict) -> dict:
    text = " ".join(
        str(payload.get(key) or "")
        for key in ("name", "description", "rich_description")
    ).lower()
    dimensions = []
    for key in ("depth", "width", "height"):
        try:
            value = float(payload.get(key) or 0)
        except (TypeError, ValueError):
            value = 0
        if value > 0:
            dimensions.append(value)
    return {
        "text": text,
        "max_dimension_cm": max(dimensions) if dimensions else None,
        "has_pet_toy_evidence": any(term in text for term in ("игрушка", "собак", "кошек", "животн")),
        "has_play_complex_evidence": any(term in text for term in PLAY_COMPLEX_TERMS),
        "has_tunnel_evidence": any(term in text for term in TUNNEL_TERMS),
        "has_training_evidence": any(term in text for term in TRAINING_TERMS),
    }


def _selection_flags(candidate: dict, product_profile: dict) -> list[str]:
    type_name = str(candidate.get("type_name") or "").lower()
    flags: list[str] = []
    max_dimension_cm = product_profile.get("max_dimension_cm")

    if "игровой комплекс" in type_name:
        if not product_profile.get("has_play_complex_evidence"):
            flags.append("blocked:play_complex_without_product_fact")
        if max_dimension_cm is not None and max_dimension_cm < 40:
            flags.append("blocked:play_complex_too_large_for_small_item_facts")
        if not flags:
            flags.append("alignment:play_complex_fact")
        return flags

    if "тоннель" in type_name:
        if product_profile.get("has_tunnel_evidence"):
            flags.append("alignment:tunnel_fact")
        else:
            flags.append("blocked:tunnel_without_product_fact")
        return flags

    if "дрессиров" in type_name:
        if product_profile.get("has_training_evidence"):
            flags.append("alignment:training_fact")
        else:
            flags.append("blocked:training_without_product_fact")
        return flags

    if "игрушка" in type_name:
        if product_profile.get("has_pet_toy_evidence"):
            flags.append("alignment:pet_toy_fact")
        else:
            flags.append("blocked:pet_toy_without_product_fact")
        return flags

    if "животн" in type_name:
        flags.append("blocked:generic_animal_type_without_direct_product_fact")
    return flags


def _score_candidate(candidate: dict) -> int:
    flags = set(candidate.get("semantic_flags") or [])
    score = 0
    type_name = str(candidate.get("type_name") or "").lower()
    selection_flags = set(candidate.get("selection_flags") or [])
    if (
        "blocked:children_toys_category" in flags
        or "blocked:ozon_import_rejected_pair" in flags
        or "blocked:category_id_inherited_from_parent_node" in flags
        or any(flag.startswith("blocked:") for flag in selection_flags)
    ):
        return -100
    if "игрушка" in type_name:
        score += 60
    if "игровой" in type_name:
        score += 45
    if "тоннель" in type_name:
        score += 35
    if "дрессиров" in type_name:
        score += 25
    if "животн" in type_name:
        score += 20
    if candidate.get("attribute_probe", {}).get("attribute_count", 0) > 0:
        score += 15
    return score


def _increment(counter: dict[str, int], key: Any) -> None:
    label = str(key or "unknown")
    counter[label] = counter.get(label, 0) + 1


def _build_candidate_block_summary(candidates: list[dict], safe_candidates: list[dict]) -> dict:
    summary: dict[str, Any] = {
        "candidate_count": len(candidates),
        "safe_candidate_count": len(safe_candidates),
        "category_id_source_counts": {},
        "import_safety_counts": {},
        "validation_error_counts": {},
        "semantic_flag_counts": {},
        "selection_flag_counts": {},
        "attribute_probe_counts": {},
    }

    for candidate in candidates:
        validation = candidate.get("category_type_validation") or {}
        _increment(summary["category_id_source_counts"], candidate.get("category_id_source"))

        if validation.get("pair_safe_for_import") is False or candidate.get("pair_safe_for_import") is False:
            _increment(summary["import_safety_counts"], "unsafe_for_import")
        elif validation.get("pair_safe_for_import") is True or candidate.get("pair_safe_for_import") is True:
            _increment(summary["import_safety_counts"], "safe_for_import")
        else:
            _increment(summary["import_safety_counts"], "unknown")

        if validation.get("error_code"):
            _increment(summary["validation_error_counts"], validation.get("error_code"))

        for flag in candidate.get("semantic_flags") or []:
            _increment(summary["semantic_flag_counts"], flag)
        for flag in candidate.get("selection_flags") or []:
            _increment(summary["selection_flag_counts"], flag)

        probe = candidate.get("attribute_probe") or {}
        if probe.get("success"):
            _increment(summary["attribute_probe_counts"], "success")
        elif probe.get("skipped"):
            _increment(summary["attribute_probe_counts"], "skipped")
        elif probe:
            _increment(summary["attribute_probe_counts"], "failed")
        else:
            _increment(summary["attribute_probe_counts"], "not_probed")

    return summary


def _candidate_block_reasons(candidate: dict) -> list[str]:
    reasons: list[str] = []
    validation = candidate.get("category_type_validation") or {}
    if validation.get("error_code"):
        reasons.append(str(validation["error_code"]))
    if validation.get("pair_safe_for_import") is False or candidate.get("pair_safe_for_import") is False:
        reasons.append(str(validation.get("import_safety_error_code") or "unsafe_for_import"))
    for flag in list(candidate.get("semantic_flags") or []) + list(candidate.get("selection_flags") or []):
        if str(flag).startswith("blocked:"):
            reasons.append(str(flag).removeprefix("blocked:"))
    probe = candidate.get("attribute_probe") or {}
    if probe and not probe.get("success") and probe.get("reason"):
        reasons.append(str(probe["reason"]))
    return list(dict.fromkeys(reasons))


def _build_manual_category_selection_brief(
    payload: dict,
    candidates: list[dict],
    safe_candidates: list[dict],
    summary: dict,
    safety_flags: dict,
) -> dict | None:
    if safe_candidates:
        return None

    current_pair = {
        "description_category_id": payload.get("description_category_id"),
        "type_id": payload.get("type_id"),
    }
    current_candidates = [
        candidate
        for candidate in candidates
        if candidate.get("description_category_id") == current_pair["description_category_id"]
        and candidate.get("type_id") == current_pair["type_id"]
    ]
    other_blocked = [candidate for candidate in candidates if candidate not in current_candidates]
    top_blocked = []
    for candidate in (current_candidates + other_blocked)[:5]:
        top_blocked.append(
            {
                "description_category_id": candidate.get("description_category_id"),
                "type_id": candidate.get("type_id"),
                "type_name": candidate.get("type_name"),
                "category_path": candidate.get("category_path"),
                "block_reasons": _candidate_block_reasons(candidate),
            }
        )

    return {
        "action_required": "manual_seller_category_selection",
        "offer_id": payload.get("offer_id"),
        "current_bad_pair": current_pair,
        "product_facts": {
            "name": payload.get("name"),
            "dimensions_cm": {
                "depth": payload.get("depth"),
                "width": payload.get("width"),
                "height": payload.get("height"),
            },
        },
        "automation_blocked_reason": "no_safe_importable_category_type_pair",
        "candidate_block_summary": summary,
        "top_blocked_candidates": top_blocked,
        "required_manual_evidence": [
            "Exact Seller UI category path for this dog toy product.",
            "Exact Seller UI type name or official metadata endpoint response for the selected pair.",
            "Read-only attribute metadata probe proving the pair accepts required attributes.",
        ],
        "safety_flags": safety_flags,
    }


async def _probe_attributes(cache: OzonCategoryMetadataCache, candidates: list[dict], limit: int) -> None:
    for candidate in candidates[:limit]:
        validation = candidate.get("category_type_validation") or {}
        if not validation.get("valid"):
            candidate["attribute_probe"] = {
                "success": False,
                "skipped": True,
                "reason": validation.get("error_code") or "invalid_category_type_pair",
                "endpoint": "v1/description-category/attribute",
            }
            continue
        try:
            response = await cache.client.get_category_attributes(
                int(candidate["description_category_id"]),
                int(candidate["type_id"]),
                language="RU",
            )
            attributes = cache._extract_attributes(response)
            candidate["attribute_probe"] = {
                "success": bool(attributes),
                "endpoint": "v1/description-category/attribute",
                "attribute_count": len(attributes),
                "required_attribute_count": sum(1 for item in attributes if item.get("is_required") or item.get("required")),
                "http_status": response.get("_http_status") if isinstance(response, dict) else None,
            }
        except Exception as exc:  # noqa: BLE001 - report evidence, do not hide read-only transport errors.
            candidate["attribute_probe"] = {
                "success": False,
                "endpoint": "v1/description-category/attribute",
                "error_type": type(exc).__name__,
                "error_summary": str(exc)[:500],
            }


async def _cache_recommended_metadata(cache: OzonCategoryMetadataCache, candidate: dict | None) -> dict:
    if not candidate:
        return {"success": False, "skipped": True, "reason": "no_recommended_candidate"}
    probe = candidate.get("attribute_probe") or {}
    if not probe.get("success"):
        return {"success": False, "skipped": True, "reason": "attribute_probe_not_successful"}
    try:
        metadata = await cache.refresh(
            int(candidate["description_category_id"]),
            int(candidate["type_id"]),
            language="RU",
        )
    except Exception as exc:  # noqa: BLE001 - report read-only cache refresh failure.
        return {
            "success": False,
            "skipped": False,
            "error_type": type(exc).__name__,
            "error_summary": str(exc)[:500],
        }
    return {
        "success": True,
        "description_category_id": metadata.get("description_category_id"),
        "type_id": metadata.get("type_id"),
        "attribute_count": len(metadata.get("attributes") or []),
        "required_attribute_count": len(metadata.get("required_attribute_ids") or []),
        "dictionary_attribute_count": len(metadata.get("dictionary_attribute_ids") or []),
    }


async def build_report(
    run_id: str = DEFAULT_RUN_ID,
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    probe_attribute_limit: int = 5,
) -> dict[str, Any]:
    package_dir = preflight_dir / run_id
    payload = _load_json(package_dir / "payload.json")
    product_profile = _product_fact_profile(payload)
    cache = OzonCategoryMetadataCache(cache_dir=cache_dir)
    leaves = cache.list_category_type_leaves(root_description_category_id=PET_ROOT_CATEGORY_ID, include_disabled=False)

    candidates = []
    rejected_count = 0
    for leaf in leaves:
        candidate = dict(leaf)
        candidate["semantic_flags"] = _semantic_flags(candidate)
        candidate["selection_flags"] = _selection_flags(candidate, product_profile)
        validation = candidate.get("category_type_validation") or {}
        if not validation.get("valid"):
            rejected_count += 1
        if candidate["semantic_flags"] or validation.get("error_code") == "category_type_pair_rejected_by_ozon_import":
            candidates.append(candidate)

    candidates.sort(
        key=lambda item: (
            "blocked:ozon_import_rejected_pair" not in item.get("semantic_flags", []),
            _score_candidate(item),
            item.get("type_name") or "",
        ),
        reverse=True,
    )

    await _probe_attributes(cache, candidates, probe_attribute_limit)
    for candidate in candidates:
        candidate["semantic_score"] = _score_candidate(candidate)

    safe_candidates = [
        item
        for item in candidates
        if item.get("semantic_score", 0) > 0
        and item.get("category_type_validation", {}).get("valid")
        and item.get("category_type_validation", {}).get("pair_safe_for_import") is not False
        and item.get("attribute_probe", {}).get("success")
        and any(str(flag).startswith("alignment:") for flag in item.get("selection_flags", []))
        and "blocked:children_toys_category" not in item.get("semantic_flags", [])
        and "blocked:ozon_import_rejected_pair" not in item.get("semantic_flags", [])
        and "blocked:category_id_inherited_from_parent_node" not in item.get("semantic_flags", [])
        and not any(str(flag).startswith("blocked:") for flag in item.get("selection_flags", []))
    ]
    safe_candidates.sort(key=lambda item: item.get("semantic_score", 0), reverse=True)
    recommended_metadata_cache = await _cache_recommended_metadata(
        cache,
        safe_candidates[0] if safe_candidates else None,
    )
    candidate_block_summary = _build_candidate_block_summary(candidates, safe_candidates)
    safety_flags = {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "children_toys_replacement_allowed": False,
    }

    report = {
        "success": True,
        "generated_at": _utc_now(),
        "run_id": run_id,
        "read_only": True,
        "endpoints": ["category_tree_cache", "v1/description-category/attribute"],
        "language": "RU",
        "error": None,
        "pet_root_description_category_id": PET_ROOT_CATEGORY_ID,
        "current_payload_pair": {
            "description_category_id": payload.get("description_category_id"),
            "type_id": payload.get("type_id"),
        },
        "current_payload_name": payload.get("name"),
        "product_fact_profile": {
            key: value for key, value in product_profile.items() if key != "text"
        },
        "candidate_count": len(candidates),
        "pet_type_leaf_count": len(leaves),
        "rejected_count": rejected_count,
        "safe_candidate_count": len(safe_candidates),
        "safe_replacement_found": bool(safe_candidates),
        "recommended_candidate": safe_candidates[0] if safe_candidates else None,
        "selection_status": "recommended" if safe_candidates else "blocked",
        "candidate_block_summary": candidate_block_summary,
        "manual_category_selection_brief": _build_manual_category_selection_brief(
            payload,
            candidates,
            safe_candidates,
            candidate_block_summary,
            safety_flags,
        ),
        "blocking_reasons": [] if safe_candidates else [
            "no_candidate_passed_strict_product_fact_alignment",
            "do_not_use_generic_pet_or_children_toy_replacement_without direct payload evidence".replace(" ", "_"),
        ],
        "next_actions": [] if safe_candidates else [
            "Use only read-only Ozon category/type metadata or manual Seller category selection to identify an exact dog toy type.",
            "Any real update for PLATFORM-7 requires a separate idempotent update strategy and new human confirmation.",
        ],
        "recommended_metadata_cache": recommended_metadata_cache,
        "candidates": candidates,
        "safety_flags": safety_flags,
    }

    package_dir.mkdir(parents=True, exist_ok=True)
    output_path = package_dir / "pet_category_type_candidates_read_only.json"
    tmp_path = output_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(output_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--probe-attribute-limit", type=int, default=5)
    args = parser.parse_args()

    report = asyncio.run(
        build_report(
            run_id=args.run_id,
            preflight_dir=args.preflight_dir,
            cache_dir=args.cache_dir,
            probe_attribute_limit=args.probe_attribute_limit,
        )
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "candidate_count": report["candidate_count"],
                "safe_candidate_count": report["safe_candidate_count"],
                "recommended_candidate": report["recommended_candidate"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
