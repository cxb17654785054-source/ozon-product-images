# -*- coding: utf-8 -*-
"""Hard-gated Ozon category/type selection from AI Top-K proposals."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR, OzonCategoryMetadataCache

DEFAULT_MIN_AI_CONFIDENCE = 0.75
DEFAULT_AMBIGUITY_CONFIDENCE_DELTA = 0.08


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _official_leaf_index(leaves: list[dict]) -> dict[tuple[int, int], dict]:
    indexed: dict[tuple[int, int], dict] = {}
    for leaf in leaves:
        category_id = _as_int(leaf.get("description_category_id"))
        type_id = _as_int(leaf.get("type_id"))
        if category_id is None or type_id is None:
            continue
        indexed[(category_id, type_id)] = leaf
    return indexed


def _flatten_official_category_type_leaves(tree: dict | None) -> list[dict]:
    categories = tree.get("categories") if isinstance(tree, dict) else None
    if not isinstance(categories, list):
        return []

    leaves: list[dict] = []

    def walk(
        node: Any,
        active_category_id: int | None = None,
        active_category_name: str = "",
        category_path: tuple[str, ...] = (),
        inherited_disabled: bool = False,
    ) -> None:
        if not isinstance(node, dict):
            return

        node_disabled = inherited_disabled or bool(node.get("disabled"))
        current_category_id = active_category_id
        current_category_name = active_category_name
        current_category_path = category_path
        raw_category_id = node.get("description_category_id") or node.get("category_id")
        category_name = str(node.get("category_name") or "").strip()

        if raw_category_id not in (None, ""):
            current_category_id = _as_int(raw_category_id) or active_category_id
            current_category_name = category_name or active_category_name
            if category_name:
                current_category_path = category_path + (category_name,)

        raw_type_id = node.get("type_id")
        if raw_type_id not in (None, "") and current_category_id is not None and not node_disabled:
            type_id = _as_int(raw_type_id)
            if type_id is not None:
                type_name = str(node.get("type_name") or node.get("name") or "").strip()
                leaves.append(
                    {
                        "description_category_id": current_category_id,
                        "category_name": current_category_name,
                        "type_id": type_id,
                        "type_name": type_name,
                        "category_path": list(current_category_path),
                        "full_path": list(current_category_path + ((type_name,) if type_name else ())),
                        "disabled": node_disabled,
                        "source": "category_tree_cache",
                    }
                )

        for child in node.get("children") or node.get("childs") or []:
            walk(
                child,
                active_category_id=current_category_id,
                active_category_name=current_category_name,
                category_path=current_category_path,
                inherited_disabled=node_disabled,
            )

        raw_types = node.get("types") or node.get("children_type") or node.get("product_types") or []
        if isinstance(raw_types, list) and current_category_id is not None:
            for item in raw_types:
                if not isinstance(item, dict):
                    continue
                type_id = _as_int(item.get("type_id") or item.get("id"))
                item_disabled = node_disabled or bool(item.get("disabled"))
                if type_id is None or item_disabled:
                    continue
                type_name = str(item.get("type_name") or item.get("name") or "").strip()
                leaves.append(
                    {
                        "description_category_id": current_category_id,
                        "category_name": current_category_name,
                        "type_id": type_id,
                        "type_name": type_name,
                        "category_path": list(current_category_path),
                        "full_path": list(current_category_path + ((type_name,) if type_name else ())),
                        "disabled": item_disabled,
                        "source": "category_tree_cache",
                    }
                )

    for category in categories:
        walk(category)

    leaves.sort(key=lambda item: (item["category_path"], item["type_name"], item["type_id"]))
    return leaves


def _gate_ai_candidate(
    proposal: dict,
    official_leaves: dict[tuple[int, int], dict],
    cache: OzonCategoryMetadataCache,
    min_confidence: float,
) -> dict:
    category_id = _as_int(proposal.get("description_category_id"))
    type_id = _as_int(proposal.get("type_id"))
    confidence = _as_float(proposal.get("confidence"))
    block_reasons: list[str] = []

    if category_id is None or type_id is None:
        validation = {
            "valid": False,
            "verified": False,
            "error_code": "category_type_pair_invalid_input",
        }
    else:
        validation = cache.validate_category_type_pair(category_id, type_id)

    official_leaf = official_leaves.get((category_id, type_id)) if category_id is not None and type_id is not None else None
    if official_leaf is None:
        block_reasons.append(validation.get("error_code") or "category_type_pair_not_in_official_tree")

    if not validation.get("valid"):
        error_code = validation.get("error_code") or "category_type_pair_invalid"
        if error_code not in block_reasons:
            block_reasons.append(error_code)

    if validation.get("pair_safe_for_import") is False:
        block_reasons.append(validation.get("import_safety_error_code") or "category_type_pair_not_safe_for_import")

    if proposal.get("attribute_probe_success") and validation.get("pair_safe_for_import") is not True:
        block_reasons.append("attribute_probe_success_is_not_import_safety_evidence")

    if confidence < min_confidence:
        block_reasons.append("ai_confidence_below_threshold")

    if official_leaf and validation.get("pair_safe_for_import") is not True:
        block_reasons.append("missing_positive_import_safety_evidence")

    gated = {
        "description_category_id": category_id,
        "type_id": type_id,
        "confidence": confidence,
        "reason": proposal.get("reason") or "",
        "ai_proposal": dict(proposal),
        "official_tree_match": bool(official_leaf),
        "category_name": official_leaf.get("category_name") if official_leaf else None,
        "type_name": official_leaf.get("type_name") if official_leaf else proposal.get("type_name"),
        "category_path": official_leaf.get("category_path") if official_leaf else [],
        "category_id_source": validation.get("category_id_source"),
        "pair_safe_for_import": validation.get("pair_safe_for_import"),
        "category_type_validation": validation,
        "block_reasons": list(dict.fromkeys(block_reasons)),
    }
    gated["gate_status"] = "passed" if not gated["block_reasons"] else "blocked"
    return gated


def _selection_from_passed_candidates(
    passed_candidates: list[dict],
    ambiguity_confidence_delta: float,
) -> tuple[str, dict | None, list[str]]:
    if not passed_candidates:
        return "blocked", None, ["no_ai_candidate_passed_hard_gates"]

    ranked = sorted(passed_candidates, key=lambda item: item.get("confidence", 0.0), reverse=True)
    if len(ranked) > 1:
        top_confidence = ranked[0].get("confidence", 0.0)
        second_confidence = ranked[1].get("confidence", 0.0)
        if top_confidence - second_confidence <= ambiguity_confidence_delta:
            return "blocked", None, ["ambiguous_ai_topk_candidates"]

    return "recommended", ranked[0], []


def select_category_type_from_ai_topk(
    product_payload: dict,
    ai_topk: list[dict],
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    min_confidence: float = DEFAULT_MIN_AI_CONFIDENCE,
    ambiguity_confidence_delta: float = DEFAULT_AMBIGUITY_CONFIDENCE_DELTA,
) -> dict:
    """Select a category/type pair from AI Top-K proposals with non-negotiable Ozon gates.

    AI is allowed to rank semantic matches only. It cannot invent IDs, override
    official tree validation, override real Ozon import rejection evidence, or
    treat the attributes endpoint as proof that a pair can be imported.
    """
    cache = OzonCategoryMetadataCache(cache_dir=cache_dir)
    leaves = _flatten_official_category_type_leaves(cache.load_category_tree())
    official_leaves = _official_leaf_index(leaves)

    gated_candidates = [
        _gate_ai_candidate(
            proposal=proposal if isinstance(proposal, dict) else {},
            official_leaves=official_leaves,
            cache=cache,
            min_confidence=min_confidence,
        )
        for proposal in (ai_topk or [])
    ]
    passed_candidates = [item for item in gated_candidates if item["gate_status"] == "passed"]
    selection_status, recommended_candidate, blocking_reasons = _selection_from_passed_candidates(
        passed_candidates,
        ambiguity_confidence_delta=ambiguity_confidence_delta,
    )

    return {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "product_name": product_payload.get("name") if isinstance(product_payload, dict) else None,
        "full_tree_flattened_count": len(leaves),
        "official_candidate_count": len(official_leaves),
        "ai_candidate_count": len(ai_topk or []),
        "min_confidence": min_confidence,
        "ambiguity_confidence_delta": ambiguity_confidence_delta,
        "selection_status": selection_status,
        "recommended_candidate": recommended_candidate,
        "blocking_reasons": blocking_reasons,
        "gated_candidates": gated_candidates,
        "hard_gates": [
            "candidate_must_exist_in_official_tree",
            "real_ozon_import_rejection_blocks_pair",
            "inherited_parent_category_id_blocks_import",
            "attribute_probe_success_is_not_import_safety_evidence",
            "low_confidence_or_ambiguous_topk_blocks",
        ],
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "batch_write_performed": False,
        },
    }
