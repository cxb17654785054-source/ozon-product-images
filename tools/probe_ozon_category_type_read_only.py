"""Offline read-only Ozon category/type probe for LP-style preflight runs."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RUN_ID = "LP-7-20260603121221"
DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_CACHE_DIR = Path("data/ozon_metadata")
DEFAULT_REJECTED_PAIR = (17028968, 95238)
CONFLICT_STATUS_METADATA_LIVE_VALID_BUT_IMPORT_REJECTED = "metadata_live_valid_but_import_rejected"

DOG_TOY_TERMS = (
    "dog",
    "toy",
    "pet toy",
    "игруш",
    "собак",
    "питом",
    "животн",
    "懈谐褉褍褕",
    "褋芯斜邪泻",
    "卸懈胁芯褌",
)

SEMANTIC_BOOST_RULES = (
    ("pet_supplies_path", "path contains Товары для животных", ("товары для животных",), 90, "path"),
    ("toy", "name/path contains игруш/игров", ("игруш", "игров"), 80, "full"),
    ("dog", "name/path contains собак", ("собак",), 70, "full"),
    ("animal_pet", "name/path contains животн", ("животн",), 45, "full"),
    ("ball", "name/path contains мяч", ("мяч",), 25, "full"),
    ("rope", "name/path contains канат", ("канат",), 25, "full"),
    ("chew", "name/path contains жев/грыз", ("жев", "грыз"), 25, "full"),
    ("squeaker", "name/path contains пищал", ("пищал",), 25, "full"),
    ("interactive", "name/path contains интерактив", ("интерактив",), 25, "full"),
)

SEMANTIC_PENALTY_RULES = (
    ("shoes", "name/path contains обувь", ("обувь",), -80),
    ("clothes", "name/path contains одежд", ("одежд",), -70),
    ("collar", "name/path contains ошейник", ("ошейник",), -80),
    ("muzzle", "name/path contains намордник", ("намордник",), -80),
    ("address_tag", "name/path contains адресник", ("адресник",), -80),
    ("bag", "name/path contains пакет", ("пакет",), -50),
    ("hygiene", "name/path contains гигиен", ("гигиен",), -60),
    ("food", "name/path contains корм", ("корм",), -80),
    ("furniture", "name/path contains мебель", ("мебель",), -60),
    ("veterinary", "name/path contains ветеринар/ветапт", ("ветеринар", "ветапт"), -80),
)

SAFETY_FLAGS = {
    "live_api_called": False,
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
    "ocr_performed": False,
    "vision_performed": False,
    "ai_provider_called": False,
    "collection_1688_performed": False,
}

ATTRIBUTE_ENDPOINT = "v1/description-category/attribute"
DEFAULT_OZON_API_BASE = "https://api-seller.ozon.ru"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _resolve_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT_DIR / path


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_json_object(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = _load_json(path)
    return data if isinstance(data, dict) else {}


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _pair_key(category_id: Any, type_id: Any) -> str:
    return f"{category_id}/{type_id}"


def _load_rejected_pairs(cache_dir: Path) -> dict[str, dict[str, Any]]:
    rejected: dict[str, dict[str, Any]] = {}
    path = cache_dir / "rejected_category_type_pairs.json"
    data = _load_json_object(path)
    for item in data.get("pairs") or []:
        if not isinstance(item, dict):
            continue
        category_id = _as_int(item.get("description_category_id"))
        type_id = _as_int(item.get("type_id"))
        if category_id is None or type_id is None:
            continue
        pair = dict(item)
        pair.setdefault("source", data.get("source") or "rejected_category_type_pairs_cache")
        rejected[_pair_key(category_id, type_id)] = pair

    default_key = _pair_key(*DEFAULT_REJECTED_PAIR)
    rejected.setdefault(
        default_key,
        {
            "description_category_id": DEFAULT_REJECTED_PAIR[0],
            "type_id": DEFAULT_REJECTED_PAIR[1],
            "source": "tool_default_guardrail",
            "error_code": "description_category_has_no_description_type",
        },
    )
    return rejected


def _load_positive_pairs(cache_dir: Path) -> dict[str, dict[str, Any]]:
    positive: dict[str, dict[str, Any]] = {}
    data = _load_json_object(cache_dir / "positive_category_type_pairs.json")
    for item in data.get("pairs") or []:
        if not isinstance(item, dict):
            continue
        category_id = _as_int(item.get("description_category_id"))
        type_id = _as_int(item.get("type_id"))
        if category_id is not None and type_id is not None:
            positive[_pair_key(category_id, type_id)] = dict(item)
    return positive


def _metadata_path(cache_dir: Path, category_id: int, type_id: int) -> Path:
    return cache_dir / f"category_{category_id}_type_{type_id}.json"


def _metadata_probe(cache_dir: Path, category_id: int, type_id: int) -> dict[str, Any]:
    path = _metadata_path(cache_dir, category_id, type_id)
    probe: dict[str, Any] = {
        "attribute_metadata_path": str(path),
        "attribute_metadata_exists": path.exists(),
        "attribute_metadata_valid": False,
        "attribute_count": 0,
        "required_attribute_count": 0,
    }
    if not path.exists():
        probe["block_reason"] = "missing_attribute_metadata"
        return probe

    try:
        data = _load_json_object(path)
    except (OSError, json.JSONDecodeError) as exc:
        probe["block_reason"] = "attribute_metadata_unreadable"
        probe["error_summary"] = str(exc)[:300]
        return probe

    attributes = data.get("attributes") or []
    required_ids = data.get("required_attribute_ids") or []
    probe["attribute_metadata_valid"] = isinstance(attributes, list) or isinstance(required_ids, list)
    probe["attribute_count"] = len(attributes) if isinstance(attributes, list) else 0
    probe["required_attribute_count"] = len(required_ids) if isinstance(required_ids, list) else 0
    if not probe["attribute_metadata_valid"]:
        probe["block_reason"] = "attribute_metadata_shape_invalid"
    return probe


def _extract_attributes(response: dict[str, Any]) -> list[dict[str, Any]]:
    result = response.get("result", response)
    if isinstance(result, dict):
        attributes = result.get("attributes") or result.get("items") or []
    else:
        attributes = result
    return attributes if isinstance(attributes, list) else []


def _normalize_attribute(item: dict[str, Any]) -> dict[str, Any] | None:
    attribute_id = _as_int(item.get("id") or item.get("attribute_id"))
    if attribute_id is None:
        return None
    dictionary_id = _as_int(item.get("dictionary_id") or 0) or 0
    return {
        "id": attribute_id,
        "name": str(item.get("name") or item.get("attribute_name") or ""),
        "is_required": bool(item.get("is_required") or item.get("required")),
        "has_dictionary": bool(dictionary_id or item.get("is_dictionary")),
        "dictionary_id": dictionary_id,
        "type": str(item.get("type") or item.get("attribute_type") or ""),
    }


def _metadata_from_attribute_response(category_id: int, type_id: int, response: dict[str, Any]) -> dict[str, Any]:
    normalized_attributes = []
    required_ids = []
    optional_ids = []
    dictionary_ids = []

    for item in _extract_attributes(response):
        if not isinstance(item, dict):
            continue
        attribute = _normalize_attribute(item)
        if not attribute:
            continue
        normalized_attributes.append(attribute)
        if attribute["is_required"]:
            required_ids.append(attribute["id"])
        else:
            optional_ids.append(attribute["id"])
        if attribute["has_dictionary"]:
            dictionary_ids.append(attribute["id"])

    return {
        "description_category_id": category_id,
        "type_id": type_id,
        "language": "RU",
        "required_attribute_ids": required_ids,
        "optional_attribute_ids": optional_ids,
        "dictionary_attribute_ids": dictionary_ids,
        "dictionary_values": {},
        "attributes": normalized_attributes,
        "source": "ozon_seller_api_live_read_only_attribute",
        "endpoint": f"/{ATTRIBUTE_ENDPOINT}",
        "cached_at": _utc_now(),
        "read_only_probe": True,
        "dictionary_values_fetched": False,
    }


async def _fetch_attribute_metadata_live(category_id: int, type_id: int) -> dict[str, Any]:
    client_id = os.environ.get("OZON_CLIENT_ID", "").strip()
    api_key = os.environ.get("OZON_API_KEY", "").strip()
    if not client_id or not api_key:
        return {
            "success": False,
            "error_code": "ozon_api_env_not_configured",
            "endpoint": f"/{ATTRIBUTE_ENDPOINT}",
        }

    base_url = os.environ.get("OZON_API_BASE", DEFAULT_OZON_API_BASE).strip().rstrip("/")
    url = f"{base_url}/{ATTRIBUTE_ENDPOINT}"
    payload = {
        "description_category_id": category_id,
        "type_id": type_id,
        "language": "RU",
    }
    headers = {
        "Client-Id": client_id,
        "Api-Key": api_key,
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException:
        return {"success": False, "error_code": "request_timeout", "endpoint": f"/{ATTRIBUTE_ENDPOINT}"}
    except httpx.NetworkError as exc:
        return {
            "success": False,
            "error_code": "network_error",
            "endpoint": f"/{ATTRIBUTE_ENDPOINT}",
            "error_summary": str(exc)[:300],
        }

    try:
        data = response.json()
    except ValueError:
        return {
            "success": False,
            "error_code": "non_json_response",
            "endpoint": f"/{ATTRIBUTE_ENDPOINT}",
            "http_status": response.status_code,
            "body_preview": response.text[:200].replace("\n", " ").replace("\r", " "),
        }

    if response.status_code != 200:
        return {
            "success": False,
            "error_code": "http_error",
            "endpoint": f"/{ATTRIBUTE_ENDPOINT}",
            "http_status": response.status_code,
            "response_error": data.get("message") or data.get("error") if isinstance(data, dict) else None,
        }
    if isinstance(data, dict) and data.get("error"):
        return {
            "success": False,
            "error_code": "api_error",
            "endpoint": f"/{ATTRIBUTE_ENDPOINT}",
            "response_error": data.get("error"),
        }
    return {
        "success": True,
        "endpoint": f"/{ATTRIBUTE_ENDPOINT}",
        "http_status": response.status_code,
        "response": data if isinstance(data, dict) else {"result": data},
    }


async def _fill_missing_attribute_metadata_live(
    cache_dir: Path,
    candidates: list[dict[str, Any]],
    limit: int,
) -> dict[str, Any]:
    capped_limit = max(0, min(int(limit), 10))
    eligible = [
        item
        for item in candidates
        if not item.get("rejected")
        and not item.get("disabled")
        and item.get("status") == "missing_attribute_metadata"
    ][:capped_limit]
    results = []
    successful_pairs = []

    for item in eligible:
        category_id = int(item["description_category_id"])
        type_id = int(item["type_id"])
        pair = _pair_key(category_id, type_id)
        result = await _fetch_attribute_metadata_live(category_id, type_id)
        entry = {
            "pair": pair,
            "description_category_id": category_id,
            "type_id": type_id,
            "endpoint": f"/{ATTRIBUTE_ENDPOINT}",
            "success": bool(result.get("success")),
            "error_code": result.get("error_code"),
            "http_status": result.get("http_status"),
        }
        if result.get("success"):
            metadata = _metadata_from_attribute_response(category_id, type_id, result["response"])
            _write_json_atomic(_metadata_path(cache_dir, category_id, type_id), metadata)
            entry["attribute_count"] = len(metadata["attributes"])
            entry["required_attribute_count"] = len(metadata["required_attribute_ids"])
            entry["metadata_path"] = str(_metadata_path(cache_dir, category_id, type_id))
            successful_pairs.append(pair)
        results.append(entry)

    return {
        "enabled": True,
        "endpoint_allowlist": [f"/{ATTRIBUTE_ENDPOINT}"],
        "requested_limit": limit,
        "effective_limit": capped_limit,
        "eligible_candidate_count": len(eligible),
        "queried_pair_count": len(results),
        "queried_pairs": [item["pair"] for item in results],
        "successful_metadata_pair_count": len(successful_pairs),
        "successful_metadata_pairs": successful_pairs,
        "results": results,
    }


def _node_text(node: dict[str, Any], category_path: tuple[str, ...]) -> str:
    parts = [
        node.get("category_name"),
        node.get("type_name"),
        node.get("name"),
        *category_path,
    ]
    return " ".join(str(part) for part in parts if part).lower()


def _path_text(category_path: list[str] | tuple[str, ...]) -> str:
    return " ".join(str(part) for part in category_path if part).lower()


def _candidate_text(candidate: dict[str, Any]) -> str:
    parts = [
        candidate.get("category_name"),
        candidate.get("type_name"),
        *(candidate.get("category_path") or []),
        *(candidate.get("full_path") or []),
    ]
    return " ".join(str(part) for part in parts if part).lower()


def _semantic_rank(candidate: dict[str, Any]) -> dict[str, Any]:
    full_text = _candidate_text(candidate)
    path_text = _path_text(candidate.get("category_path") or [])
    boosts = []
    penalties = []
    score = 0

    for rule_id, reason, terms, points, scope in SEMANTIC_BOOST_RULES:
        haystack = path_text if scope == "path" else full_text
        matched_terms = [term for term in terms if term in haystack]
        if not matched_terms:
            continue
        boosts.append({"rule": rule_id, "reason": reason, "terms": matched_terms, "points": points})
        score += points

    for rule_id, reason, terms, points in SEMANTIC_PENALTY_RULES:
        matched_terms = [term for term in terms if term in full_text]
        if not matched_terms:
            continue
        penalties.append({"rule": rule_id, "reason": reason, "terms": matched_terms, "points": points})
        score += points

    boost_rules = {item["rule"] for item in boosts}
    pair = _pair_key(candidate.get("description_category_id"), candidate.get("type_id"))
    review_flags = []
    if pair == "17028668/95194":
        review_flags.append("not_recommended_formal_mapping")
    if pair == "17028968/97667":
        review_flags.append("review_only")

    return {
        "semantic_score": score,
        "semantic_boosts": boosts,
        "semantic_penalties": penalties,
        "semantic_summary": {
            "strong_dog_toy_match": "toy" in boost_rules and "dog" in boost_rules,
            "pet_toy_match": "toy" in boost_rules
            and ("pet_supplies_path" in boost_rules or "animal_pet" in boost_rules),
            "has_toy_signal": "toy" in boost_rules,
            "has_dog_signal": "dog" in boost_rules,
            "has_pet_or_animal_signal": "pet_supplies_path" in boost_rules or "animal_pet" in boost_rules,
        },
        "review_flags": review_flags,
    }


def _attach_semantic_rank(candidate: dict[str, Any]) -> dict[str, Any]:
    ranked = dict(candidate)
    ranked.update(_semantic_rank(ranked))
    return ranked


def _matches_dog_toy(node: dict[str, Any], category_path: tuple[str, ...]) -> bool:
    text = _node_text(node, category_path)
    return any(term.lower() in text for term in DOG_TOY_TERMS)


def _walk_tree(
    node: Any,
    *,
    active_category_id: int | None = None,
    active_category_name: str = "",
    category_path: tuple[str, ...] = (),
    inherited_disabled: bool = False,
) -> list[dict[str, Any]]:
    if not isinstance(node, dict):
        return []

    node_disabled = inherited_disabled or bool(node.get("disabled"))
    current_category_id = active_category_id
    current_category_name = active_category_name
    current_path = category_path

    raw_category_id = node.get("description_category_id") or node.get("category_id")
    category_name = str(node.get("category_name") or "").strip()
    if raw_category_id not in (None, ""):
        current_category_id = _as_int(raw_category_id) or active_category_id
        current_category_name = category_name or active_category_name
        if category_name:
            current_path = category_path + (category_name,)

    leaves: list[dict[str, Any]] = []
    raw_type_id = node.get("type_id")
    if raw_type_id not in (None, "") and current_category_id is not None:
        type_id = _as_int(raw_type_id)
        if type_id is not None:
            type_name = str(node.get("type_name") or node.get("name") or "").strip()
            leaves.append(
                {
                    "description_category_id": current_category_id,
                    "category_name": current_category_name,
                    "type_id": type_id,
                    "type_name": type_name,
                    "category_path": list(current_path),
                    "full_path": list(current_path + ((type_name,) if type_name else ())),
                    "disabled": node_disabled,
                    "source": "category_tree_cache",
                    "matched_dog_toy_terms": [term for term in DOG_TOY_TERMS if term.lower() in _node_text(node, current_path)],
                }
            )

    raw_types = node.get("types") or node.get("children_type") or node.get("product_types") or []
    if isinstance(raw_types, list) and current_category_id is not None:
        for item in raw_types:
            if not isinstance(item, dict):
                continue
            type_id = _as_int(item.get("type_id") or item.get("id"))
            if type_id is None:
                continue
            type_name = str(item.get("type_name") or item.get("name") or "").strip()
            leaves.append(
                {
                    "description_category_id": current_category_id,
                    "category_name": current_category_name,
                    "type_id": type_id,
                    "type_name": type_name,
                    "category_path": list(current_path),
                    "full_path": list(current_path + ((type_name,) if type_name else ())),
                    "disabled": node_disabled or bool(item.get("disabled")),
                    "source": "category_tree_cache",
                    "matched_dog_toy_terms": [term for term in DOG_TOY_TERMS if term.lower() in _node_text(item, current_path)],
                }
            )

    children = node.get("children") or node.get("childs") or []
    if isinstance(children, list):
        for child in children:
            leaves.extend(
                _walk_tree(
                    child,
                    active_category_id=current_category_id,
                    active_category_name=current_category_name,
                    category_path=current_path,
                    inherited_disabled=node_disabled,
                )
            )
    return leaves


def _tree_candidates(category_tree: dict[str, Any]) -> list[dict[str, Any]]:
    categories = category_tree.get("categories") or []
    leaves: list[dict[str, Any]] = []
    if isinstance(categories, list):
        for node in categories:
            leaves.extend(_walk_tree(node))
    ranked = [_attach_semantic_rank(leaf) for leaf in leaves]
    return [
        leaf
        for leaf in ranked
        if leaf.get("semantic_score", 0) > 0
        or _matches_dog_toy(leaf, tuple(leaf.get("category_path") or []))
    ]


def _current_payload_candidate(payload: dict[str, Any]) -> dict[str, Any] | None:
    category_id = _as_int(payload.get("description_category_id"))
    type_id = _as_int(payload.get("type_id"))
    if category_id is None or type_id is None:
        return None
    return {
        "description_category_id": category_id,
        "type_id": type_id,
        "category_name": None,
        "type_name": None,
        "category_path": [],
        "full_path": [],
        "disabled": False,
        "source": "current_preflight_payload",
        "matched_dog_toy_terms": ["current_payload_pair"],
        "semantic_score": 0,
        "semantic_boosts": [],
        "semantic_penalties": [],
        "semantic_summary": {
            "strong_dog_toy_match": False,
            "pet_toy_match": False,
            "has_toy_signal": False,
            "has_dog_signal": False,
            "has_pet_or_animal_signal": False,
        },
        "review_flags": ["current_payload_pair"],
    }


def _merge_candidates(candidates: list[dict[str, Any]], current: dict[str, Any] | None) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        category_id = _as_int(candidate.get("description_category_id"))
        type_id = _as_int(candidate.get("type_id"))
        if category_id is None or type_id is None:
            continue
        merged[_pair_key(category_id, type_id)] = _attach_semantic_rank(candidate)
    if current:
        key = _pair_key(current["description_category_id"], current["type_id"])
        if key in merged:
            sources = {str(merged[key].get("source")), str(current.get("source"))}
            merged[key]["source"] = "+".join(sorted(source for source in sources if source and source != "None"))
            merged[key].setdefault("matched_dog_toy_terms", []).append("current_payload_pair")
            merged[key].setdefault("review_flags", []).append("current_payload_pair")
        else:
            merged[key] = current
    return list(merged.values())


def _semantic_sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    summary = item.get("semantic_summary") or {}
    penalty_points = sum(abs(int(p.get("points", 0))) for p in item.get("semantic_penalties") or [])
    return (
        not summary.get("strong_dog_toy_match"),
        not summary.get("pet_toy_match"),
        -int(item.get("semantic_score") or 0),
        penalty_points,
        item.get("pair") or _pair_key(item.get("description_category_id"), item.get("type_id")),
    )


def _worth_live_read_only_metadata(candidate: dict[str, Any]) -> bool:
    if candidate.get("rejected") or candidate.get("disabled"):
        return False
    if "not_recommended_formal_mapping" in (candidate.get("review_flags") or []):
        return False
    if candidate.get("attribute_probe", {}).get("attribute_metadata_exists"):
        return False
    summary = candidate.get("semantic_summary") or {}
    return bool(
        summary.get("strong_dog_toy_match")
        or summary.get("pet_toy_match")
    )


def _conflict_status(candidate: dict[str, Any]) -> str | None:
    if not candidate.get("rejected"):
        return None
    probe = candidate.get("attribute_probe") or {}
    if probe.get("attribute_metadata_exists") and probe.get("attribute_metadata_valid"):
        return CONFLICT_STATUS_METADATA_LIVE_VALID_BUT_IMPORT_REJECTED
    return None


def _classify_candidates(
    candidates: list[dict[str, Any]],
    cache_dir: Path,
    rejected_pairs: dict[str, dict[str, Any]],
    positive_pairs: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    missing_metadata: list[dict[str, Any]] = []

    for item in candidates:
        category_id = int(item["description_category_id"])
        type_id = int(item["type_id"])
        key = _pair_key(category_id, type_id)
        candidate = dict(item)
        candidate["pair"] = key
        candidate["rejected"] = key in rejected_pairs
        candidate["rejected_evidence"] = rejected_pairs.get(key)
        candidate["positive_evidence_present"] = key in positive_pairs
        candidate["attribute_probe"] = _metadata_probe(cache_dir, category_id, type_id)
        candidate["conflict_status"] = _conflict_status(candidate)
        if candidate["conflict_status"]:
            candidate.setdefault("review_flags", []).append(candidate["conflict_status"])
            candidate.setdefault("review_flags", []).append("manual_review_required")
            candidate["positive_pair_allowed"] = False
            candidate["formal_mapping_allowed"] = False
        candidate["worth_live_read_only_metadata"] = _worth_live_read_only_metadata(candidate)
        candidate["formal_mapping_recommendation"] = "review_required"
        if "not_recommended_formal_mapping" in (candidate.get("review_flags") or []):
            candidate["formal_mapping_recommendation"] = "do_not_recommend_formal_mapping"
        elif candidate.get("conflict_status") == CONFLICT_STATUS_METADATA_LIVE_VALID_BUT_IMPORT_REJECTED:
            candidate["formal_mapping_recommendation"] = "manual_review_required_import_rejected"
        elif "review_only" in (candidate.get("review_flags") or []):
            candidate["formal_mapping_recommendation"] = "review_only"
        candidate["usable_from_cache"] = (
            not candidate["rejected"]
            and not candidate.get("disabled")
            and candidate["attribute_probe"].get("attribute_metadata_exists")
            and candidate["attribute_probe"].get("attribute_metadata_valid")
        )
        if candidate["rejected"]:
            candidate["status"] = candidate.get("conflict_status") or "rejected_excluded"
            rejected.append(candidate)
        elif not candidate["attribute_probe"].get("attribute_metadata_exists"):
            candidate["status"] = "missing_attribute_metadata"
            missing_metadata.append(candidate)
        elif candidate["usable_from_cache"]:
            candidate["status"] = "usable_from_cache"
            accepted.append(candidate)
        else:
            candidate["status"] = "blocked"
            missing_metadata.append(candidate)

    return (
        sorted(accepted, key=_semantic_sort_key),
        sorted(rejected, key=_semantic_sort_key),
        sorted(missing_metadata, key=_semantic_sort_key),
    )


def _build_positive_draft(report: dict[str, Any]) -> dict[str, Any]:
    usable = report.get("usable_candidate_pairs") or []
    pairs = []
    for item in usable:
        pairs.append(
            {
                "description_category_id": item.get("description_category_id"),
                "type_id": item.get("type_id"),
                "family_key": "FM-004",
                "status": "draft_only_not_approved",
                "evidence_source": report.get("report_path"),
                "checked_at": report.get("generated_at"),
                "seller_ui_category_path": None,
                "notes": "Draft generated by offline read-only probe; requires human evidence before promotion.",
            }
        )
    return {
        "generated_at": report.get("generated_at"),
        "source": "probe_ozon_category_type_read_only.py",
        "draft_only": True,
        "pairs": pairs,
    }


def build_report(
    *,
    run_id: str,
    preflight_dir: Path,
    cache_dir: Path,
    output_path: Path | None,
    write_positive_draft: bool,
    live_read_only: bool = False,
    live_limit: int = 10,
) -> dict[str, Any]:
    preflight_dir = _resolve_path(preflight_dir)
    cache_dir = _resolve_path(cache_dir)
    package_dir = preflight_dir / run_id
    payload_path = package_dir / "payload.json"
    category_tree_path = cache_dir / "category_tree.json"
    report_path = output_path or package_dir / "category_type_probe_evidence_read_only.json"
    report_path = _resolve_path(report_path)

    payload = _load_json_object(payload_path)
    if not payload:
        raise FileNotFoundError(f"payload JSON object not found: {payload_path}")
    category_tree = _load_json_object(category_tree_path)
    if not category_tree:
        raise FileNotFoundError(f"category tree cache not found: {category_tree_path}")

    rejected_pairs = _load_rejected_pairs(cache_dir)
    positive_pairs = _load_positive_pairs(cache_dir)
    candidates = _merge_candidates(_tree_candidates(category_tree), _current_payload_candidate(payload))
    usable, rejected, missing_metadata = _classify_candidates(candidates, cache_dir, rejected_pairs, positive_pairs)
    ranked_candidates = sorted(usable + missing_metadata + rejected, key=_semantic_sort_key)
    ranked_non_rejected_candidates = [item for item in ranked_candidates if not item.get("rejected")]

    live_attribute_probe = {
        "enabled": False,
        "endpoint_allowlist": [f"/{ATTRIBUTE_ENDPOINT}"],
        "requested_limit": live_limit,
        "effective_limit": 0,
        "queried_pair_count": 0,
        "queried_pairs": [],
        "successful_metadata_pair_count": 0,
        "successful_metadata_pairs": [],
        "results": [],
    }
    if live_read_only:
        live_attribute_probe = asyncio.run(
            _fill_missing_attribute_metadata_live(cache_dir, missing_metadata, live_limit)
        )
        usable, rejected, missing_metadata = _classify_candidates(candidates, cache_dir, rejected_pairs, positive_pairs)
        ranked_candidates = sorted(usable + missing_metadata + rejected, key=_semantic_sort_key)
        ranked_non_rejected_candidates = [item for item in ranked_candidates if not item.get("rejected")]

    unique_gap = None
    if not usable:
        if missing_metadata:
            unique_gap = "no_non_rejected_dog_toy_candidate_with_attribute_metadata"
        elif rejected:
            unique_gap = "only_rejected_dog_toy_pairs_found"
        else:
            unique_gap = "no_dog_toy_candidate_pair_found_in_local_category_tree_cache"

    report: dict[str, Any] = {
        "success": True,
        "generated_at": _utc_now(),
        "run_id": run_id,
        "offline_cache_mode": True,
        "read_only": True,
        "live_api_allowed": bool(live_read_only),
        "live_read_only_mode": bool(live_read_only),
        "live_attribute_probe": live_attribute_probe,
        "payload_path": str(payload_path),
        "package_dir": str(package_dir),
        "cache_dir": str(cache_dir),
        "category_tree_path": str(category_tree_path),
        "report_path": str(report_path),
        "product_context": {
            "offer_id": payload.get("offer_id"),
            "product_id": payload.get("product_id"),
            "name": payload.get("name"),
            "family_key": "FM-004",
        },
        "current_payload_pair": {
            "description_category_id": payload.get("description_category_id"),
            "type_id": payload.get("type_id"),
            "rejected": _pair_key(payload.get("description_category_id"), payload.get("type_id")) in rejected_pairs,
        },
        "required_excluded_pair": {
            "description_category_id": DEFAULT_REJECTED_PAIR[0],
            "type_id": DEFAULT_REJECTED_PAIR[1],
            "excluded": _pair_key(*DEFAULT_REJECTED_PAIR) in rejected_pairs,
        },
        "candidate_pair_count": len(candidates),
        "semantic_ranking": {
            "rules_version": 1,
            "strong_dog_toy_candidate_found": any(
                (item.get("semantic_summary") or {}).get("strong_dog_toy_match")
                and not item.get("rejected")
                and "not_recommended_formal_mapping" not in (item.get("review_flags") or [])
                for item in ranked_non_rejected_candidates
            ),
            "top_20_candidate_pairs": ranked_non_rejected_candidates[:20],
            "live_read_only_metadata_candidates": [
                item for item in ranked_non_rejected_candidates if item.get("worth_live_read_only_metadata")
            ][:20],
            "forced_review_rules": {
                "17028668/95194": "do_not_recommend_formal_mapping",
                "17028968/97667": "review_only",
                "17028968/95238": CONFLICT_STATUS_METADATA_LIVE_VALID_BUT_IMPORT_REJECTED,
            },
        },
        "conflict_pair_statuses": [
            item for item in rejected if item.get("conflict_status")
        ],
        "usable_candidate_count": len(usable),
        "rejected_excluded_count": len(rejected),
        "missing_attribute_metadata_count": len(missing_metadata),
        "usable_candidate_pairs": usable,
        "rejected_excluded_pairs": rejected,
        "missing_attribute_metadata_pairs": missing_metadata,
        "unique_gap": unique_gap,
        "positive_draft_path": None,
        "positive_draft_written": False,
        "safety_flags": {
            **SAFETY_FLAGS,
            "live_api_called": live_attribute_probe.get("queried_pair_count", 0) > 0,
            "live_attribute_read_only_performed": live_attribute_probe.get("queried_pair_count", 0) > 0,
        },
    }

    _write_json_atomic(report_path, report)
    if write_positive_draft:
        draft_path = cache_dir / "positive_category_type_pairs_input.json"
        _write_json_atomic(draft_path, _build_positive_draft(report))
        report["positive_draft_path"] = str(draft_path)
        report["positive_draft_written"] = True
        _write_json_atomic(report_path, report)
    return report


def _stdout_summary(report: dict[str, Any]) -> dict[str, Any]:
    def slim(items: list[dict[str, Any]], limit: int = 10) -> list[dict[str, Any]]:
        result = []
        for item in items[:limit]:
            probe = item.get("attribute_probe") or {}
            result.append(
                {
                    "pair": item.get("pair"),
                    "description_category_id": item.get("description_category_id"),
                    "type_id": item.get("type_id"),
                    "type_name": item.get("type_name"),
                    "category_path": item.get("category_path"),
                    "status": item.get("status"),
                    "conflict_status": item.get("conflict_status"),
                    "rejected": item.get("rejected"),
                    "rejected_evidence": item.get("rejected_evidence"),
                    "semantic_score": item.get("semantic_score"),
                    "semantic_boosts": item.get("semantic_boosts"),
                    "semantic_penalties": item.get("semantic_penalties"),
                    "semantic_summary": item.get("semantic_summary"),
                    "review_flags": item.get("review_flags"),
                    "formal_mapping_recommendation": item.get("formal_mapping_recommendation"),
                    "positive_pair_allowed": item.get("positive_pair_allowed"),
                    "formal_mapping_allowed": item.get("formal_mapping_allowed"),
                    "worth_live_read_only_metadata": item.get("worth_live_read_only_metadata"),
                    "attribute_metadata_exists": probe.get("attribute_metadata_exists"),
                    "attribute_metadata_path": probe.get("attribute_metadata_path"),
                }
            )
        return result

    return {
        "success": report["success"],
        "run_id": report["run_id"],
        "offline_cache_mode": report["offline_cache_mode"],
        "report_path": report["report_path"],
        "package_dir": report["package_dir"],
        "current_payload_pair": report["current_payload_pair"],
        "candidate_pair_count": report["candidate_pair_count"],
        "semantic_ranking": {
            "strong_dog_toy_candidate_found": report["semantic_ranking"]["strong_dog_toy_candidate_found"],
            "top_20_candidate_pairs": slim(report["semantic_ranking"]["top_20_candidate_pairs"], limit=20),
            "live_read_only_metadata_candidates": slim(
                report["semantic_ranking"]["live_read_only_metadata_candidates"],
                limit=20,
            ),
            "forced_review_rules": report["semantic_ranking"]["forced_review_rules"],
        },
        "conflict_pair_statuses": slim(report.get("conflict_pair_statuses") or []),
        "usable_candidate_count": report["usable_candidate_count"],
        "rejected_excluded_count": report["rejected_excluded_count"],
        "missing_attribute_metadata_count": report["missing_attribute_metadata_count"],
        "usable_candidate_pairs": slim(report["usable_candidate_pairs"]),
        "rejected_excluded_pairs": slim(report["rejected_excluded_pairs"]),
        "missing_attribute_metadata_pairs": slim(report["missing_attribute_metadata_pairs"]),
        "unique_gap": report["unique_gap"],
        "positive_draft_written": report["positive_draft_written"],
        "positive_draft_path": report["positive_draft_path"],
        "live_attribute_probe": {
            "enabled": report["live_attribute_probe"]["enabled"],
            "endpoint_allowlist": report["live_attribute_probe"]["endpoint_allowlist"],
            "effective_limit": report["live_attribute_probe"]["effective_limit"],
            "queried_pair_count": report["live_attribute_probe"]["queried_pair_count"],
            "queried_pairs": report["live_attribute_probe"]["queried_pairs"],
            "successful_metadata_pair_count": report["live_attribute_probe"]["successful_metadata_pair_count"],
            "successful_metadata_pairs": report["live_attribute_probe"]["successful_metadata_pairs"],
            "results": report["live_attribute_probe"]["results"],
        },
        "safety_flags": report["safety_flags"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--output-path", type=Path, default=None)
    parser.add_argument(
        "--write-positive-draft",
        action="store_true",
        help="Write positive_category_type_pairs_input.json as draft only; disabled by default.",
    )
    parser.add_argument(
        "--live-read-only",
        action="store_true",
        help="Explicitly allow read-only live calls to /v1/description-category/attribute for missing metadata.",
    )
    parser.add_argument(
        "--live-limit",
        type=int,
        default=10,
        help="Maximum live-read-only candidate pairs to query; hard-capped at 10.",
    )
    args = parser.parse_args(argv)

    report = build_report(
        run_id=args.run_id,
        preflight_dir=args.preflight_dir,
        cache_dir=args.cache_dir,
        output_path=args.output_path,
        write_positive_draft=args.write_positive_draft,
        live_read_only=args.live_read_only,
        live_limit=args.live_limit,
    )
    print(json.dumps(_stdout_summary(report), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
