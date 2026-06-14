# -*- coding: utf-8 -*-
"""Read-only full-tree Ozon category/type resolver."""
from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR, OzonCategoryMetadataCache

DEFAULT_MIN_SCORE = 6.0
DEFAULT_AMBIGUITY_SCORE_DELTA = 1.5
DEFAULT_MAX_CANDIDATES = 20

_TOKEN_RE = re.compile(r"[0-9A-Za-zА-Яа-яЁё]+", re.UNICODE)
_STOPWORDS = {
    "and",
    "by",
    "for",
    "of",
    "the",
    "with",
    "без",
    "в",
    "для",
    "из",
    "и",
    "или",
    "к",
    "на",
    "от",
    "по",
    "под",
    "при",
    "с",
    "см",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _tokenize(value: Any) -> list[str]:
    text = str(value or "").casefold()
    return [token for token in _TOKEN_RE.findall(text) if token not in _STOPWORDS and len(token) > 1]


def _product_search_text(product_payload: dict) -> str:
    if not isinstance(product_payload, dict):
        return ""
    parts = [
        product_payload.get("name"),
        product_payload.get("title"),
        product_payload.get("description"),
    ]
    for key in ("attributes", "facts", "listing_fact_package"):
        value = product_payload.get(key)
        if isinstance(value, dict):
            parts.extend(str(item) for item in value.values() if item not in (None, ""))
    return " ".join(str(part) for part in parts if part not in (None, ""))


def _candidate_text(candidate: dict) -> str:
    full_path = candidate.get("full_path")
    if isinstance(full_path, list):
        return " ".join(str(item) for item in full_path)
    return " ".join(
        str(candidate.get(key) or "")
        for key in ("category_name", "type_name")
    )


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _flatten_category_type_leaves(tree: dict | None) -> list[dict]:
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

        children = node.get("children") or node.get("childs") or []
        if isinstance(children, list):
            for child in children:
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


def _score_candidate(product_tokens: set[str], candidate: dict) -> tuple[float, list[str]]:
    type_tokens = set(_tokenize(candidate.get("type_name")))
    path_tokens = set(_tokenize(_candidate_text(candidate)))
    matched_type_tokens = sorted(product_tokens & type_tokens)
    matched_path_tokens = sorted((product_tokens & path_tokens) - set(matched_type_tokens))

    score = float(len(matched_type_tokens) * 3 + len(matched_path_tokens))
    if type_tokens and type_tokens.issubset(product_tokens):
        score += 3.0
    if matched_type_tokens and len(matched_type_tokens) == len(type_tokens):
        score += 1.0
    return score, matched_type_tokens + matched_path_tokens


def _gate_candidate(
    candidate: dict,
    score: float,
    matched_tokens: list[str],
    min_score: float,
    cache: OzonCategoryMetadataCache,
    validation_cache: dict[tuple[int | None, int | None], dict] | None = None,
) -> dict:
    validation_key = (candidate.get("description_category_id"), candidate.get("type_id"))
    if validation_cache is not None and validation_key in validation_cache:
        validation = validation_cache[validation_key]
    else:
        validation = cache.validate_category_type_pair(*validation_key)
        if validation_cache is not None:
            validation_cache[validation_key] = validation
    block_reasons: list[str] = []

    if score < min_score:
        block_reasons.append("category_type_score_below_threshold")
    if not validation.get("valid"):
        block_reasons.append(validation.get("error_code") or "category_type_pair_invalid")
    if validation.get("pair_safe_for_import") is not True:
        block_reasons.append(validation.get("import_safety_error_code") or "missing_positive_import_safety_evidence")

    result = {
        "description_category_id": candidate.get("description_category_id"),
        "type_id": candidate.get("type_id"),
        "category_name": candidate.get("category_name"),
        "type_name": candidate.get("type_name"),
        "category_path": candidate.get("category_path") or [],
        "score": score,
        "matched_tokens": matched_tokens,
        "category_id_source": validation.get("category_id_source"),
        "pair_safe_for_import": validation.get("pair_safe_for_import"),
        "category_type_validation": validation,
        "block_reasons": list(dict.fromkeys(block_reasons)),
    }
    result["gate_status"] = "passed" if not result["block_reasons"] else "blocked"
    return result


def _select_candidate(passed_candidates: list[dict], ambiguity_score_delta: float) -> tuple[str, dict | None, list[str]]:
    if not passed_candidates:
        return "blocked", None, ["no_category_type_candidate_passed_hard_gates"]

    ranked = sorted(passed_candidates, key=lambda item: item.get("score", 0.0), reverse=True)
    if len(ranked) > 1:
        top_score = float(ranked[0].get("score") or 0.0)
        second_score = float(ranked[1].get("score") or 0.0)
        if top_score - second_score <= ambiguity_score_delta:
            return "blocked", None, ["ambiguous_full_tree_category_type_candidates"]

    return "recommended", ranked[0], []


def _manual_brief(product_payload: dict, current_pair: dict | None, top_candidates: list[dict]) -> dict:
    return {
        "action_required": "manual_seller_category_selection",
        "product_name": product_payload.get("name") if isinstance(product_payload, dict) else None,
        "current_pair": current_pair,
        "top_blocked_candidates": [
            {
                "description_category_id": item.get("description_category_id"),
                "type_id": item.get("type_id"),
                "category_name": item.get("category_name"),
                "type_name": item.get("type_name"),
                "score": item.get("score"),
                "block_reasons": item.get("block_reasons") or [],
            }
            for item in top_candidates[:5]
            if item.get("gate_status") == "blocked"
        ],
        "required_evidence": [
            "exact_seller_ui_category_path",
            "exact_description_category_id",
            "exact_type_id",
            "read_only_attribute_metadata_probe",
        ],
    }


def resolve_category_type(
    product_payload: dict,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    min_score: float = DEFAULT_MIN_SCORE,
    ambiguity_score_delta: float = DEFAULT_AMBIGUITY_SCORE_DELTA,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
    validation_cache: dict[tuple[int | None, int | None], dict] | None = None,
) -> dict:
    """Resolve a product to an Ozon category/type pair using the full cached official tree.

    The resolver is intentionally read-only. It can recommend only pairs that
    are present in the local official tree cache, have not been rejected by real
    Ozon import evidence, and carry positive import-safety metadata.
    """
    cache = OzonCategoryMetadataCache(cache_dir=cache_dir)
    leaves = _flatten_category_type_leaves(cache.load_category_tree())
    product_tokens = set(_tokenize(_product_search_text(product_payload if isinstance(product_payload, dict) else {})))

    scored_candidates = []
    for leaf in leaves:
        score, matched_tokens = _score_candidate(product_tokens, leaf)
        if score <= 0:
            continue
        scored_candidates.append(
            _gate_candidate(
                leaf,
                score,
                matched_tokens,
                min_score=min_score,
                cache=cache,
                validation_cache=validation_cache,
            )
        )

    scored_candidates.sort(
        key=lambda item: (
            item["gate_status"] != "passed",
            -float(item.get("score") or 0.0),
            item.get("category_name") or "",
            item.get("type_name") or "",
        )
    )
    top_candidates = scored_candidates[:max_candidates]
    passed_candidates = [item for item in scored_candidates if item["gate_status"] == "passed"]
    selection_status, recommended_candidate, blocking_reasons = _select_candidate(
        passed_candidates,
        ambiguity_score_delta=ambiguity_score_delta,
    )

    current_pair = None
    if isinstance(product_payload, dict):
        current_pair = {
            "description_category_id": product_payload.get("description_category_id"),
            "type_id": product_payload.get("type_id"),
        }

    result = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "product_name": product_payload.get("name") if isinstance(product_payload, dict) else None,
        "full_tree_candidate_count": len(leaves),
        "scored_candidate_count": len(scored_candidates),
        "passed_candidate_count": len(passed_candidates),
        "min_score": min_score,
        "ambiguity_score_delta": ambiguity_score_delta,
        "selection_status": selection_status,
        "recommended_candidate": recommended_candidate,
        "blocking_reasons": blocking_reasons,
        "top_candidates": top_candidates,
        "hard_gates": [
            "scan_full_official_category_tree",
            "candidate_must_exist_in_official_tree",
            "real_ozon_import_rejection_blocks_pair",
            "positive_import_safety_evidence_required",
            "low_score_or_ambiguous_candidates_block",
        ],
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "batch_write_performed": False,
        },
    }
    if selection_status == "blocked":
        result["manual_category_selection_brief"] = _manual_brief(
            product_payload if isinstance(product_payload, dict) else {},
            current_pair=current_pair,
            top_candidates=top_candidates,
        )
    return result
