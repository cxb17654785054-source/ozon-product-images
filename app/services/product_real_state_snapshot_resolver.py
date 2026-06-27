"""Product Real-State Snapshot Resolver.

Read-only resolver for product real Ozon identifiers from approved local artifacts.
Does not query DB, Ozon API, or any external services.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def resolve_product_real_state_snapshot(
    *,
    product_id: int | str | None,
    operator_acceptance_dir: Path | str = "data/operator_acceptance",
) -> dict:
    """Resolve product real state snapshot from approved local artifacts.

    This function is pure and read-only:
    - No DB reads
    - No Ozon API calls
    - No external service calls
    - Only reads from deterministic approved artifact filenames

    Args:
        product_id: Product ID to resolve (required).
        operator_acceptance_dir: Directory containing operator acceptance artifacts.

    Returns:
        Dict with product real state snapshot including ozon_product_id, sku, etc.
        If no artifact found, returns empty snapshot with warning.
    """
    if product_id is None:
        return {
            "product_id": None,
            "ozon_product_id": None,
            "sku": None,
            "offer_id": None,
            "task_id": None,
            "card_exists": False,
            "source": None,
            "source_kind": None,
            "warnings": ["REAL_STATE_PRODUCT_ID_NONE"],
        }

    product_id = int(product_id)
    base_dir = Path(operator_acceptance_dir)

    # Try primary source: product_{id}_min_stock_readback_result.json
    readback_path = base_dir / f"product_{product_id}_min_stock_readback_result.json"
    result = _try_read_readback_artifact(readback_path, product_id)
    if result is not None:
        return result

    # Fallback: product_{id}_ozon_import_result.json
    import_path = base_dir / f"product_{product_id}_ozon_import_result.json"
    result = _try_read_import_artifact(import_path, product_id)
    if result is not None:
        return result

    # No approved artifact found
    return {
        "product_id": product_id,
        "ozon_product_id": None,
        "sku": None,
        "offer_id": None,
        "task_id": None,
        "card_exists": False,
        "source": None,
        "source_kind": None,
        "warnings": ["REAL_STATE_LOCAL_ARTIFACT_NOT_FOUND"],
    }


def _try_read_readback_artifact(path: Path, expected_product_id: int) -> dict | None:
    """Try to read from min_stock_readback_result artifact.

    Args:
        path: Path to the readback artifact file.
        expected_product_id: Expected product ID to validate.

    Returns:
        Snapshot dict if valid, None if file not found or invalid.
    """
    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(data, dict):
        return None

    # Validate product ID match
    local_product_id = data.get("local_product_id")
    if local_product_id is not None and int(local_product_id) != expected_product_id:
        return {
            "product_id": expected_product_id,
            "ozon_product_id": None,
            "sku": None,
            "offer_id": None,
            "task_id": None,
            "card_exists": False,
            "source": str(path),
            "source_kind": None,
            "warnings": ["REAL_STATE_LOCAL_ARTIFACT_PRODUCT_MISMATCH"],
        }

    # Extract values
    ozon_product_id = data.get("ozon_product_id")
    sku = data.get("sku")
    offer_id = data.get("offer_id")
    card_exists = data.get("card_exists", False)

    return {
        "product_id": expected_product_id,
        "ozon_product_id": ozon_product_id,
        "sku": sku,
        "offer_id": offer_id,
        "task_id": None,
        "card_exists": bool(card_exists),
        "source": str(path),
        "source_kind": "LOCAL_REAL_STATE_READBACK_ARTIFACT",
        "warnings": [],
    }


def _try_read_import_artifact(path: Path, expected_product_id: int) -> dict | None:
    """Try to read from ozon_import_result artifact.

    Args:
        path: Path to the import artifact file.
        expected_product_id: Expected product ID to validate.

    Returns:
        Snapshot dict if valid, None if file not found or invalid.
    """
    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(data, dict):
        return None

    # Get first item from items array
    items = data.get("items", [])
    if not items or not isinstance(items, list):
        return None

    item = items[0]
    if not isinstance(item, dict):
        return None

    # Validate offer_id matches expected pattern
    offer_id = item.get("offer_id")
    expected_offer_id = f"PLATFORM-{expected_product_id}"
    if offer_id and offer_id != expected_offer_id:
        return {
            "product_id": expected_product_id,
            "ozon_product_id": None,
            "sku": None,
            "offer_id": None,
            "task_id": None,
            "card_exists": False,
            "source": str(path),
            "source_kind": None,
            "warnings": ["REAL_STATE_LOCAL_ARTIFACT_PRODUCT_MISMATCH"],
        }

    # Extract values
    ozon_product_id = item.get("product_id")
    task_id = data.get("task_id")
    status = data.get("status")
    card_exists = status == "imported"

    return {
        "product_id": expected_product_id,
        "ozon_product_id": ozon_product_id,
        "sku": None,  # SKU not available in import result
        "offer_id": offer_id,
        "task_id": task_id,
        "card_exists": card_exists,
        "source": str(path),
        "source_kind": "LOCAL_REAL_STATE_IMPORT_ARTIFACT",
        "warnings": [],
    }
