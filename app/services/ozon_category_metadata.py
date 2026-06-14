# -*- coding: utf-8 -*-
"""Ozon category/type attribute metadata cache."""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.services.ozon_api import OzonAPIClient

logger = logging.getLogger("ozon.category_metadata")

DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "ozon_metadata"
MAX_DICTIONARY_PAGES = 20
DEFAULT_CACHE_TTL_DAYS = 7
REJECTED_CATEGORY_TYPE_PAIRS_FILE = "rejected_category_type_pairs.json"
POSITIVE_CATEGORY_TYPE_PAIRS_FILE = "positive_category_type_pairs.json"
CONFLICT_STATUS_METADATA_LIVE_VALID_BUT_IMPORT_REJECTED = "metadata_live_valid_but_import_rejected"


class OzonCategoryMetadataCache:
    """Fetch and persist Ozon category/type metadata needed by listing preflight."""

    def __init__(self, cache_dir: Path | str = DEFAULT_CACHE_DIR, client: Any | None = None, cache_ttl_days: int = DEFAULT_CACHE_TTL_DAYS):
        self.cache_dir = Path(cache_dir)
        self.client = client or OzonAPIClient()
        self.cache_ttl_days = cache_ttl_days

    def _cache_path(self, description_category_id: int, type_id: int) -> Path:
        return self.cache_dir / f"category_{int(description_category_id)}_type_{int(type_id)}.json"

    @property
    def category_tree_path(self) -> Path:
        return self.cache_dir / "category_tree.json"

    @property
    def rejected_category_type_pairs_path(self) -> Path:
        return self.cache_dir / REJECTED_CATEGORY_TYPE_PAIRS_FILE

    @property
    def positive_category_type_pairs_path(self) -> Path:
        return self.cache_dir / POSITIVE_CATEGORY_TYPE_PAIRS_FILE

    def load_category_tree(self) -> dict | None:
        if not self.category_tree_path.exists():
            return None
        try:
            data = json.loads(self.category_tree_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to read Ozon category tree cache %s: %s", self.category_tree_path, exc)
            return None
        return data if isinstance(data, dict) else None

    def validate_category_type_pair(self, description_category_id: int, type_id: int) -> dict:
        """Validate that a description category/type pair exists in the cached official tree."""
        try:
            target_category_id = int(description_category_id)
            target_type_id = int(type_id)
        except (TypeError, ValueError):
            return {
                "valid": False,
                "verified": False,
                "error_code": "category_type_pair_invalid_input",
            }

        tree = self.load_category_tree()
        if not tree:
            return {
                "valid": False,
                "verified": False,
                "error_code": "category_tree_cache_missing",
            }

        categories = tree.get("categories")
        if not isinstance(categories, list):
            return {
                "valid": False,
                "verified": False,
                "error_code": "category_tree_cache_invalid",
            }

        rejected_pair = self._load_rejected_category_type_pair(target_category_id, target_type_id)
        if rejected_pair:
            cached_metadata = self.load(target_category_id, target_type_id)
            metadata_attributes = cached_metadata.get("attributes") if isinstance(cached_metadata, dict) else None
            metadata_required_ids = cached_metadata.get("required_attribute_ids") if isinstance(cached_metadata, dict) else None
            metadata_live_valid = bool(
                isinstance(cached_metadata, dict)
                and (
                    (isinstance(metadata_attributes, list) and len(metadata_attributes) > 0)
                    or (isinstance(metadata_required_ids, list) and len(metadata_required_ids) > 0)
                )
            )
            return {
                "valid": False,
                "verified": True,
                "source": rejected_pair.get("source") or "ozon_import_status",
                "cached_at": rejected_pair.get("observed_at") or rejected_pair.get("checked_at"),
                "error_code": "category_type_pair_rejected_by_ozon_import",
                **(
                    {
                        "conflict_status": CONFLICT_STATUS_METADATA_LIVE_VALID_BUT_IMPORT_REJECTED,
                        "metadata_live_valid": True,
                        "manual_review_required": True,
                        "formal_mapping_allowed": False,
                        "positive_pair_allowed": False,
                        "conflict_summary": (
                            "Pair exists in metadata cache, but historical Ozon import feedback rejected it."
                        ),
                    }
                    if metadata_live_valid
                    else {}
                ),
                "ozon_error_code": rejected_pair.get("error_code"),
                "field": rejected_pair.get("field"),
                "task_id": rejected_pair.get("task_id"),
                "offer_id": rejected_pair.get("offer_id"),
                "product_id": rejected_pair.get("product_id"),
            }

        for node in categories:
            match = self._find_category_type_match(node, target_category_id, target_type_id)
            if match:
                positive_pair = self._load_positive_category_type_pair(target_category_id, target_type_id)
                pair_safe_for_import = match["pair_safe_for_import"]
                import_safety_error_code = match.get("import_safety_error_code")
                if positive_pair:
                    pair_safe_for_import = True
                    import_safety_error_code = None
                return {
                    "valid": True,
                    "verified": True,
                    "source": tree.get("source") or "ozon_seller_api",
                    "cached_at": tree.get("cached_at"),
                    "category_id_source": match["category_id_source"],
                    "pair_safe_for_import": pair_safe_for_import,
                    **(
                        {
                            "import_safety_error_code": import_safety_error_code,
                        }
                        if import_safety_error_code
                        else {}
                    ),
                    **(
                        {
                            "import_safety_source": positive_pair.get("evidence_source")
                            or positive_pair.get("source")
                            or "positive_category_type_pair_evidence",
                            "import_safety_checked_at": positive_pair.get("checked_at")
                            or positive_pair.get("observed_at"),
                            "seller_ui_category_path": positive_pair.get("seller_ui_category_path"),
                            "positive_evidence_id": positive_pair.get("evidence_id"),
                        }
                        if positive_pair
                        else {}
                    ),
                }

        return {
            "valid": False,
            "verified": True,
            "source": tree.get("source") or "ozon_seller_api",
            "cached_at": tree.get("cached_at"),
            "error_code": "category_type_pair_not_in_official_tree",
        }

    def list_category_type_leaves(
        self,
        root_description_category_id: int | None = None,
        include_disabled: bool = False,
        exclude_rejected: bool = False,
    ) -> list[dict]:
        """List type leaves from the cached Ozon tree.

        Ozon stores product type leaves as nodes under ``children``. Those leaves
        do not repeat ``description_category_id``, so the walker carries the
        nearest parent category while descending.
        """
        tree = self.load_category_tree()
        if not tree:
            return []
        categories = tree.get("categories")
        if not isinstance(categories, list):
            return []

        try:
            root_id = int(root_description_category_id) if root_description_category_id is not None else None
        except (TypeError, ValueError):
            return []

        leaves: list[dict] = []
        for node in categories:
            leaves.extend(
                self._list_type_leaves_from_node(
                    node,
                    root_description_category_id=root_id,
                    include_disabled=include_disabled,
                    exclude_rejected=exclude_rejected,
                )
            )
        leaves.sort(key=lambda item: (item["category_path"], item["type_name"], item["type_id"]))
        return leaves

    def _list_type_leaves_from_node(
        self,
        node: Any,
        root_description_category_id: int | None = None,
        include_disabled: bool = False,
        exclude_rejected: bool = False,
        active_category_id: int | None = None,
        active_category_name: str = "",
        category_path: tuple[str, ...] = (),
        root_matched: bool = False,
        inherited_disabled: bool = False,
    ) -> list[dict]:
        if not isinstance(node, dict):
            return []

        node_disabled = inherited_disabled or bool(node.get("disabled"))
        current_category_id = active_category_id
        current_category_name = active_category_name
        current_category_path = category_path
        raw_category_id = node.get("description_category_id") or node.get("category_id")
        category_name = str(node.get("category_name") or "").strip()

        if raw_category_id not in (None, ""):
            try:
                current_category_id = int(raw_category_id)
            except (TypeError, ValueError):
                current_category_id = active_category_id
            current_category_name = category_name or active_category_name
            if category_name:
                current_category_path = category_path + (category_name,)

        current_root_matched = root_matched or (
            root_description_category_id is not None and current_category_id == root_description_category_id
        )
        if root_description_category_id is None:
            current_root_matched = True

        leaves: list[dict] = []
        raw_type_id = node.get("type_id")
        if raw_type_id not in (None, "") and current_category_id is not None and current_root_matched:
            try:
                type_id = int(raw_type_id)
            except (TypeError, ValueError):
                type_id = None
            if type_id is not None and (include_disabled or not node_disabled):
                validation = self.validate_category_type_pair(current_category_id, type_id)
                if not (exclude_rejected and not validation.get("valid")):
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
                            "category_id_source": validation.get("category_id_source"),
                            "pair_safe_for_import": validation.get("pair_safe_for_import"),
                            "category_type_validation": validation,
                        }
                    )

        children = node.get("children") or node.get("childs") or []
        if isinstance(children, list):
            for child in children:
                leaves.extend(
                    self._list_type_leaves_from_node(
                        child,
                        root_description_category_id=root_description_category_id,
                        include_disabled=include_disabled,
                        exclude_rejected=exclude_rejected,
                        active_category_id=current_category_id,
                        active_category_name=current_category_name,
                        category_path=current_category_path,
                        root_matched=current_root_matched,
                        inherited_disabled=node_disabled,
                    )
                )

        raw_types = node.get("types") or node.get("children_type") or node.get("product_types") or []
        if isinstance(raw_types, list) and current_category_id is not None and current_root_matched:
            for item in raw_types:
                if not isinstance(item, dict):
                    continue
                try:
                    type_id = int(item.get("type_id") or item.get("id"))
                except (TypeError, ValueError):
                    continue
                item_disabled = node_disabled or bool(item.get("disabled"))
                if item_disabled and not include_disabled:
                    continue
                validation = self.validate_category_type_pair(current_category_id, type_id)
                if exclude_rejected and not validation.get("valid"):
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
                        "category_id_source": validation.get("category_id_source"),
                        "pair_safe_for_import": validation.get("pair_safe_for_import"),
                        "category_type_validation": validation,
                    }
                )

        return leaves

    def _load_rejected_category_type_pair(self, description_category_id: int, type_id: int) -> dict | None:
        if not self.rejected_category_type_pairs_path.exists():
            return None
        try:
            data = json.loads(self.rejected_category_type_pairs_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning(
                "Failed to read Ozon rejected category/type cache %s: %s",
                self.rejected_category_type_pairs_path,
                exc,
            )
            return None
        pairs = data.get("pairs") if isinstance(data, dict) else None
        if not isinstance(pairs, list):
            return None
        for item in pairs:
            if not isinstance(item, dict):
                continue
            try:
                rejected_category_id = int(item.get("description_category_id") or 0)
                rejected_type_id = int(item.get("type_id") or 0)
            except (TypeError, ValueError):
                continue
            if rejected_category_id == description_category_id and rejected_type_id == type_id:
                rejected = dict(item)
                rejected.setdefault("source", data.get("source") or "ozon_import_status")
                return rejected
        return None

    def _load_positive_category_type_pair(self, description_category_id: int, type_id: int) -> dict | None:
        if not self.positive_category_type_pairs_path.exists():
            return None
        try:
            data = json.loads(self.positive_category_type_pairs_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning(
                "Failed to read Ozon positive category/type cache %s: %s",
                self.positive_category_type_pairs_path,
                exc,
            )
            return None
        pairs = data.get("pairs") if isinstance(data, dict) else None
        if not isinstance(pairs, list):
            return None
        for item in pairs:
            if not isinstance(item, dict):
                continue
            try:
                positive_category_id = int(item.get("description_category_id") or 0)
                positive_type_id = int(item.get("type_id") or 0)
            except (TypeError, ValueError):
                continue
            if positive_category_id == description_category_id and positive_type_id == type_id:
                positive = dict(item)
                positive.setdefault("source", data.get("source") or "manual_positive_import_safety_evidence")
                return positive
        return None

    async def refresh_category_tree(self) -> dict:
        response = await self.client.get_category_tree()
        result = response.get("result", response)
        categories = result.get("categories", result) if isinstance(result, dict) else result
        if not isinstance(categories, list) or not categories:
            raise ValueError("Ozon category tree is empty")

        metadata = {
            "categories": categories,
            "source": "ozon_seller_api",
            "cached_at": self._utc_now(),
        }
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self.category_tree_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(self.category_tree_path)
        return metadata

    def load(self, description_category_id: int, type_id: int) -> dict | None:
        """Load cached metadata with TTL check.

        Returns None if cache doesn't exist or is expired.
        Expired caches are logged but still returned (caller can decide to refresh).
        """
        path = self._cache_path(description_category_id, type_id)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to read Ozon metadata cache %s: %s", path, exc)
            return None
        if not isinstance(data, dict):
            return None

        # Check TTL
        cached_at = data.get("cached_at")
        if cached_at:
            try:
                cached_time = datetime.fromisoformat(cached_at.replace("Z", "+00:00"))
                age_days = (datetime.now(UTC) - cached_time).days
                if age_days > self.cache_ttl_days:
                    logger.info(
                        "Ozon metadata cache expired (age=%d days, ttl=%d days) for category=%s type=%s",
                        age_days,
                        self.cache_ttl_days,
                        description_category_id,
                        type_id,
                    )
                    data["_cache_expired"] = True
                else:
                    data["_cache_expired"] = False
            except (ValueError, TypeError):
                logger.warning("Invalid cached_at timestamp in %s", path)
                data["_cache_expired"] = None
        return data

    async def refresh(self, description_category_id: int, type_id: int, language: str = "RU") -> dict:
        attributes_response = await self.client.get_category_attributes(
            int(description_category_id),
            int(type_id),
            language=language,
        )
        if isinstance(attributes_response, dict) and attributes_response.get("error"):
            raise ValueError(f"Ozon category attributes request failed: {attributes_response['error']}")
        attributes = self._extract_attributes(attributes_response)
        if not attributes:
            raise ValueError("Ozon category attributes are empty")

        required_ids = []
        optional_ids = []
        dictionary_ids = []
        normalized_attributes = []

        for item in attributes:
            attr = self._normalize_attribute(item)
            if not attr:
                continue
            normalized_attributes.append(attr)
            if attr["is_required"]:
                required_ids.append(attr["id"])
            else:
                optional_ids.append(attr["id"])
            if attr["has_dictionary"]:
                dictionary_ids.append(attr["id"])

        dictionary_values = {}
        for attribute_id in dictionary_ids:
            dictionary_values[str(attribute_id)] = await self._fetch_dictionary_values(
                int(description_category_id),
                int(type_id),
                attribute_id,
                language,
            )

        metadata = {
            "description_category_id": int(description_category_id),
            "type_id": int(type_id),
            "language": language,
            "required_attribute_ids": required_ids,
            "optional_attribute_ids": optional_ids,
            "dictionary_attribute_ids": dictionary_ids,
            "dictionary_values": dictionary_values,
            "attributes": normalized_attributes,
            "source": "ozon_seller_api",
            "cached_at": self._utc_now(),
        }
        self._write(metadata)
        return metadata

    def _write(self, metadata: dict) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self._cache_path(metadata["description_category_id"], metadata["type_id"])
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(path)

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")

    @classmethod
    def _category_node_contains_type(
        cls,
        node: Any,
        description_category_id: int,
        type_id: int,
        active_category_id: int | None = None,
    ) -> bool:
        return bool(cls._find_category_type_match(node, description_category_id, type_id, active_category_id))

    @classmethod
    def _find_category_type_match(
        cls,
        node: Any,
        description_category_id: int,
        type_id: int,
        active_category_id: int | None = None,
    ) -> dict | None:
        if not isinstance(node, dict):
            return None

        current_category_id = active_category_id
        raw_category_id = node.get("description_category_id") or node.get("category_id")
        node_has_category_id = raw_category_id not in (None, "")
        if raw_category_id not in (None, ""):
            try:
                current_category_id = int(raw_category_id)
            except (TypeError, ValueError):
                current_category_id = active_category_id

        raw_type_id = node.get("type_id")
        if raw_type_id not in (None, "") and current_category_id == description_category_id:
            try:
                if int(raw_type_id) == type_id:
                    if node_has_category_id:
                        return {
                            "category_id_source": "explicit_type_node",
                            "pair_safe_for_import": True,
                        }
                    return {
                        "category_id_source": "inherited_parent",
                        "pair_safe_for_import": False,
                        "import_safety_error_code": "category_id_inherited_from_parent_node",
                    }
            except (TypeError, ValueError):
                pass

        raw_types = node.get("types") or node.get("children_type") or node.get("product_types") or []
        if isinstance(raw_types, list) and current_category_id == description_category_id:
            for item in raw_types:
                if not isinstance(item, dict):
                    continue
                try:
                    if int(item.get("type_id") or item.get("id")) == type_id:
                        return {
                            "category_id_source": "explicit_category_types_list",
                            "pair_safe_for_import": True,
                        }
                except (TypeError, ValueError):
                    continue

        children = node.get("children") or node.get("childs") or []
        if isinstance(children, list):
            for child in children:
                match = cls._find_category_type_match(child, description_category_id, type_id, current_category_id)
                if match:
                    return match

        return None

    @staticmethod
    def _extract_attributes(response: dict) -> list[dict]:
        result = response.get("result", response)
        if isinstance(result, dict):
            attributes = result.get("attributes") or result.get("items") or []
        else:
            attributes = result
        return attributes if isinstance(attributes, list) else []

    @staticmethod
    def _normalize_attribute(item: dict) -> dict | None:
        try:
            attribute_id = int(item.get("id") or item.get("attribute_id"))
        except (TypeError, ValueError):
            return None

        dictionary_id = item.get("dictionary_id") or 0
        try:
            dictionary_id = int(dictionary_id)
        except (TypeError, ValueError):
            dictionary_id = 0

        return {
            "id": attribute_id,
            "name": str(item.get("name") or item.get("attribute_name") or ""),
            "is_required": bool(item.get("is_required") or item.get("required")),
            "has_dictionary": bool(dictionary_id or item.get("is_dictionary")),
            "dictionary_id": dictionary_id,
            "type": str(item.get("type") or item.get("attribute_type") or ""),
        }

    async def _fetch_dictionary_values(
        self,
        description_category_id: int,
        type_id: int,
        attribute_id: int,
        language: str,
    ) -> list[dict]:
        values = []
        last_value_id = 0

        for _ in range(MAX_DICTIONARY_PAGES):
            response = await self.client.get_category_attribute_values(
                description_category_id=description_category_id,
                type_id=type_id,
                attribute_id=attribute_id,
                language=language,
                last_value_id=last_value_id,
            )
            if isinstance(response, dict) and response.get("error"):
                raise ValueError(
                    f"Ozon dictionary values request failed for attribute_id={attribute_id}: {response['error']}"
                )
            page_values = self._extract_dictionary_values(response)
            values.extend(page_values)
            if not response.get("has_next"):
                break
            last_value_id = int(response.get("last_value_id") or 0)
            if not last_value_id:
                break

        return values

    @staticmethod
    def _extract_dictionary_values(response: dict) -> list[dict]:
        result = response.get("result", response)
        raw_values = result.get("values", result) if isinstance(result, dict) else result
        if not isinstance(raw_values, list):
            return []

        values = []
        for item in raw_values:
            if not isinstance(item, dict):
                continue
            value_id = item.get("id") or item.get("dictionary_value_id")
            value = item.get("value") or item.get("name")
            if value_id in (None, "") or value in (None, ""):
                continue
            values.append({"id": int(value_id), "value": str(value)})
        return values


# Convenience function for direct access
def get_cached_metadata(description_category_id: int, type_id: int, cache_dir: Path | str = DEFAULT_CACHE_DIR) -> dict | None:
    """Get cached metadata without async."""
    cache = OzonCategoryMetadataCache(cache_dir)
    return cache.load(description_category_id, type_id)


def validate_category_type_pair(
    description_category_id: int,
    type_id: int,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
) -> dict:
    """Validate a category/type pair against the cached Ozon description-category tree."""
    cache = OzonCategoryMetadataCache(cache_dir)
    return cache.validate_category_type_pair(description_category_id, type_id)
