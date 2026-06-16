"""Build an offline stdout-only Ozon category/type candidate pack."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "ozon.db"
DEFAULT_CACHE_DIR = PROJECT_ROOT / "data" / "ozon_metadata"
DEFAULT_REJECTED_PAIR = (17028968, 95238)

PRODUCT_COLUMNS = (
    "id",
    "name",
    "category",
    "sku_options",
    "main_sku_name",
    "keyword_ru",
    "weight_g",
    "length_cm",
    "width_cm",
    "height_cm",
    "ozon_category_id",
    "ozon_attributes",
)

MATCH_TERMS = (
    ("pet_source_fact", ("pet", "animal", "cat", "dog", "宠物", "猫", "狗", "животн", "питом"), 24),
    ("feeding_source_fact", ("feeder", "feed", "feeding", "корм", "кормуш", "喂食", "投食"), 44),
    ("bowl_source_fact", ("bowl", "мис", "碗", "慢食"), 24),
    ("drinking_source_fact", ("drinker", "waterer", "поил", "饮水"), 30),
    ("toy_source_fact", ("toy", "игруш", "game", "play", "玩具", "互动", "益智"), 18),
    ("automatic_source_fact", ("automatic", "auto", "автомат", "авто", "自动"), 14),
    ("interactive_source_fact", ("interactive", "интерактив", "互动", "益智"), 12),
)

NEGATIVE_TERMS = (
    ("human_kids_risk", ("детск", "child", "kids", "children", "儿童"), -25),
    ("home_storage_risk", ("storage", "box", "container", "home", "хранен", "короб", "家居", "收纳"), -18),
    ("pet_hygiene_pad_risk", ("пелен", "diaper", "pee pad", "urine pad", "尿垫"), -35),
)


class OfflineOzonClient:
    """Fail loudly if a cache helper tries to leave offline mode."""

    async def get_category_tree(self):
        raise RuntimeError("offline mode forbids Ozon category tree refresh")

    async def get_category_attributes(self, *args, **kwargs):
        raise RuntimeError("offline mode forbids Ozon attribute refresh")

    async def get_category_attribute_values(self, *args, **kwargs):
        raise RuntimeError("offline mode forbids Ozon dictionary refresh")


def _ensure_project_on_path() -> None:
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def _load_offline_components():
    """Import existing components without loading project-root .env."""
    _ensure_project_on_path()
    cwd = Path.cwd()
    try:
        os.chdir(PROJECT_ROOT / "tools")
        from app.services.ozon_category_matcher import OzonCategoryMatcher
        from app.services.ozon_category_metadata import (
            OzonCategoryMetadataCache,
            validate_category_type_pair,
        )
    finally:
        os.chdir(cwd)
    return OzonCategoryMetadataCache, OzonCategoryMatcher, validate_category_type_pair


def _resolve_path(path: Path | str) -> Path:
    path = Path(path)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _sqlite_readonly_uri(path: Path) -> str:
    normalized = str(path.resolve()).replace("\\", "/")
    return f"file:{quote(normalized, safe='/:')}?mode=ro"


def _json_value(raw: Any, default: Any) -> Any:
    if raw in (None, ""):
        return default
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return default


def _clean_number(value: Any) -> float | int | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number.is_integer():
        return int(number)
    return number


def load_product_facts(product_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    db_path = _resolve_path(db_path)
    query = f"""
        select {", ".join(PRODUCT_COLUMNS)}
        from collected_products
        where id = ?
        limit 1
    """
    with sqlite3.connect(_sqlite_readonly_uri(db_path), uri=True) as con:
        con.row_factory = sqlite3.Row
        con.execute("pragma query_only = ON")
        row = con.execute(query, (int(product_id),)).fetchone()
    if row is None:
        raise ValueError(f"Product {product_id} not found in collected_products")

    sku_options = _json_value(row["sku_options"], [])
    if not isinstance(sku_options, list):
        sku_options = []
    ozon_attributes = _json_value(row["ozon_attributes"], {})
    if not isinstance(ozon_attributes, dict):
        ozon_attributes = {}

    return {
        "id": int(row["id"]),
        "name": row["name"] or "",
        "category": row["category"] or "",
        "sku": sku_options,
        "main_sku_name": row["main_sku_name"] or "",
        "keyword_ru": row["keyword_ru"] or "",
        "weight_g": _clean_number(row["weight_g"]) or 0,
        "dimensions": {
            "length_cm": _clean_number(row["length_cm"]) or 0,
            "width_cm": _clean_number(row["width_cm"]) or 0,
            "height_cm": _clean_number(row["height_cm"]) or 0,
        },
        "ozon_category_id": row["ozon_category_id"],
        "ozon_attributes": ozon_attributes,
    }


def _product_text(product_facts: dict[str, Any]) -> str:
    sku = product_facts.get("sku") or []
    sku_text = " ".join(str(item) for item in sku if item is not None)
    return " ".join(
        str(product_facts.get(field) or "")
        for field in ("name", "category", "main_sku_name", "keyword_ru")
    ) + f" {sku_text}"


def _candidate_text(leaf: dict[str, Any]) -> str:
    full_path = leaf.get("full_path") or leaf.get("category_path") or []
    return " ".join(
        [
            str(leaf.get("category_name") or ""),
            str(leaf.get("type_name") or ""),
            " ".join(str(item) for item in full_path),
        ]
    )


def _score_leaf(leaf: dict[str, Any], product_text: str, matcher_pairs: set[tuple[int, int]]) -> tuple[int, list[str]]:
    product_lower = product_text.lower()
    candidate_lower = _candidate_text(leaf).lower()
    score = 0
    reasons: list[str] = []

    for reason, terms, weight in MATCH_TERMS:
        product_hit = any(term.lower() in product_lower for term in terms)
        candidate_hit = any(term.lower() in candidate_lower for term in terms)
        if product_hit and candidate_hit:
            score += weight
            reasons.append(reason)

    for reason, terms, weight in NEGATIVE_TERMS:
        if any(term.lower() in candidate_lower for term in terms) and not any(term.lower() in product_lower for term in terms):
            score += weight
            reasons.append(reason)

    pair = (int(leaf["description_category_id"]), int(leaf["type_id"]))
    if pair in matcher_pairs:
        score += 30
        reasons.append("OzonCategoryMatcher.match_by_keywords")

    validation = leaf.get("category_type_validation") or {}
    if validation.get("pair_safe_for_import") is True:
        score += 8
        reasons.append("positive_or_explicit_import_safe_pair")
    if validation.get("pair_safe_for_import") is False:
        score -= 12
        reasons.append("inherited_category_id_import_safety_review")

    return max(score, 0), reasons or ["metadata_tree_candidate"]


def _matcher_pairs(product_facts: dict[str, Any], cache_dir: Path) -> set[tuple[int, int]]:
    _, OzonCategoryMatcher, _ = _load_offline_components()
    matcher = OzonCategoryMatcher(metadata_cache_dir=cache_dir)
    raw_candidates = matcher.match_by_keywords(
        name_cn=" ".join(
            str(product_facts.get(field) or "")
            for field in ("name", "category", "main_sku_name")
        ),
        name_ru=str(product_facts.get("keyword_ru") or ""),
        description=_product_text(product_facts),
    )
    valid_candidates = matcher.filter_invalid_category_type_pairs(raw_candidates)
    return {
        (int(candidate.category_id), int(candidate.type_id))
        for candidate in valid_candidates
        if candidate.category_id and candidate.type_id
    }


def _candidate_root_ids(product_facts: dict[str, Any], matcher_pairs: set[tuple[int, int]]) -> list[int]:
    roots: list[int] = []
    ozon_category_id = product_facts.get("ozon_category_id")
    try:
        if ozon_category_id:
            roots.append(int(ozon_category_id))
    except (TypeError, ValueError):
        pass

    roots.extend(category_id for category_id, _ in matcher_pairs)

    text = _product_text(product_facts).lower()
    pet_terms = ("pet", "animal", "cat", "dog", "宠物", "猫", "狗", "животн", "питом")
    if any(term in text for term in pet_terms):
        roots.append(17028968)

    feeding_dishes_terms = (
        "feed",
        "feeder",
        "feeding",
        "bowl",
        "drinker",
        "waterer",
        "\u043a\u043e\u0440\u043c",
        "\u043a\u043e\u0440\u043c\u0443\u0448",
        "\u0430\u0432\u0442\u043e\u043a\u043e\u0440\u043c\u0443\u0448",
        "\u043c\u0438\u0441",
        "\u043f\u043e\u0438\u043b",
    )
    legacy_feeding_dishes_pairs = {
        (17028968, 95166),
        (17028968, 95170),
        (17028968, 95244),
    }
    if any(term in text for term in feeding_dishes_terms) or matcher_pairs.intersection(legacy_feeding_dishes_pairs):
        roots.append(17028673)

    result: list[int] = []
    for root in roots:
        if root not in result:
            result.append(root)
    return result


def _default_rejected_hit(category_id: int, type_id: int) -> bool:
    return (int(category_id), int(type_id)) == DEFAULT_REJECTED_PAIR


def _required_attribute_ids(metadata: dict[str, Any] | None) -> list[int]:
    if not isinstance(metadata, dict):
        return []
    raw_ids = metadata.get("required_attribute_ids") or []
    if not isinstance(raw_ids, list):
        return []
    result = []
    for item in raw_ids:
        try:
            result.append(int(item))
        except (TypeError, ValueError):
            continue
    return result


def _candidate_from_leaf(
    *,
    leaf: dict[str, Any],
    score: int,
    match_reasons: list[str],
    validation: dict[str, Any],
    metadata: dict[str, Any] | None,
) -> dict[str, Any]:
    category_id = int(leaf["description_category_id"])
    type_id = int(leaf["type_id"])
    rejected_hit = bool(
        _default_rejected_hit(category_id, type_id)
        or validation.get("error_code") == "category_type_pair_rejected_by_ozon_import"
    )
    risk_flags: list[str] = []
    if rejected_hit:
        risk_flags.append("rejected_category_type_pair")
        score = 0
        validation = {
            **validation,
            "valid": False,
            "verified": validation.get("verified", True),
            "error_code": validation.get("error_code") or "category_type_pair_rejected_by_ozon_import",
            "ozon_error_code": validation.get("ozon_error_code") or "description_category_has_no_description_type",
            "manual_review_required": True,
            "formal_mapping_allowed": False,
        }
    if validation.get("pair_safe_for_import") is False:
        risk_flags.append("import_safety_review_required")
    if not metadata:
        risk_flags.append("attribute_metadata_missing")

    required_ids = _required_attribute_ids(metadata)
    return {
        "rank": 0,
        "description_category_id": category_id,
        "type_id": type_id,
        "category_name": leaf.get("category_name") or "",
        "type_name": leaf.get("type_name") or "",
        "category_path": leaf.get("category_path") or [],
        "score": score,
        "match_reasons": match_reasons,
        "risk_flags": risk_flags,
        "rejected_blacklist_hit": rejected_hit,
        "category_type_validation": validation,
        "attribute_metadata_available": bool(metadata),
        "required_attribute_ids": required_ids,
        "required_attribute_count": len(required_ids),
    }


def build_candidate_pack(
    product_facts: dict[str, Any],
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    top_k: int = 5,
    offline: bool = True,
) -> dict[str, Any]:
    if not offline:
        raise ValueError("category_candidate_pack only supports offline mode")

    cache_dir = _resolve_path(cache_dir)
    OzonCategoryMetadataCache, _, validate_category_type_pair = _load_offline_components()
    cache = OzonCategoryMetadataCache(cache_dir=cache_dir, client=OfflineOzonClient())
    matcher_pairs = _matcher_pairs(product_facts, cache_dir)
    root_ids = _candidate_root_ids(product_facts, matcher_pairs)
    leaves: list[dict[str, Any]] = []
    for root_id in root_ids:
        leaves.extend(
            cache.list_category_type_leaves(
                root_description_category_id=root_id,
                include_disabled=False,
                exclude_rejected=False,
            )
        )
    if not leaves:
        leaves = cache.list_category_type_leaves(include_disabled=False, exclude_rejected=False)
    product_text = _product_text(product_facts)

    candidates: list[dict[str, Any]] = []
    for leaf in leaves:
        category_id = int(leaf["description_category_id"])
        type_id = int(leaf["type_id"])
        validation = validate_category_type_pair(category_id, type_id, cache_dir=cache_dir)
        score, reasons = _score_leaf(leaf, product_text, matcher_pairs)
        metadata = cache.load(category_id, type_id)
        candidates.append(
            _candidate_from_leaf(
                leaf=leaf,
                score=score,
                match_reasons=reasons,
                validation=validation,
                metadata=metadata,
            )
        )

    candidates.sort(
        key=lambda item: (
            item["rejected_blacklist_hit"],
            -int(item["score"]),
            not item["attribute_metadata_available"],
            item["description_category_id"],
            item["type_id"],
        )
    )
    selected = candidates[: max(1, int(top_k))]
    for index, candidate in enumerate(selected, start=1):
        candidate["rank"] = index
    rejected_hits = [
        {
            "description_category_id": item["description_category_id"],
            "type_id": item["type_id"],
            "category_name": item["category_name"],
            "type_name": item["type_name"],
            "risk_flags": item["risk_flags"],
            "category_type_validation": item["category_type_validation"],
        }
        for item in candidates
        if item["rejected_blacklist_hit"]
    ]

    return {
        "pack_type": "category_candidate_pack",
        "product_id": product_facts.get("id"),
        "safety_flags": {
            "offline": True,
            "external_api_called": False,
            "db_write_performed": False,
            "file_write_performed": False,
        },
        "product_facts": product_facts,
        "cache_inputs": {
            "cache_dir": str(cache_dir),
            "category_tree": str(cache.category_tree_path),
            "rejected_category_type_pairs": str(cache.rejected_category_type_pairs_path),
            "positive_category_type_pairs": str(cache.positive_category_type_pairs_path),
            "root_description_category_ids": root_ids,
        },
        "candidate_count": len(selected),
        "total_leaf_count": len(leaves),
        "rejected_blacklist_hits": rejected_hits,
        "candidates": selected,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build an offline stdout-only Ozon category/type candidate pack."
    )
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--offline", action="store_true", help="Required: forbid live API and writes.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.offline:
        parser.error("--offline is required; live category/type lookup is not supported")
    if args.top_k < 1:
        parser.error("--top-k must be >= 1")

    product_facts = load_product_facts(args.product_id, db_path=args.db_path)
    pack = build_candidate_pack(
        product_facts,
        cache_dir=args.cache_dir,
        top_k=args.top_k,
        offline=args.offline,
    )
    print(json.dumps(pack, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
