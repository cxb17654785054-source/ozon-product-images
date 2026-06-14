# -*- coding: utf-8 -*-
"""Utility functions for collection module"""
import json
from typing import Any, Optional, Dict


def safe_json_loads(value: Optional[str], default: Any = None) -> Any:
    """Safely parse JSON string with fallback default."""
    if default is None:
        default = []
    if not value or value == "[]" or value == "{}":
        return default
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return default


def extract_price_cny(data: dict, default: float = 0.0) -> float:
    """Extract price from 1688 SKU data with fallback chain.

    Priority: discountPrice > salePrice > price
    """
    price_val = data.get('discountPrice') or data.get('salePrice') or data.get('price', default)
    try:
        return float(str(price_val).replace('"', '').strip())
    except (ValueError, TypeError):
        return default


def clean_sku_name(name: str) -> str:
    """Clean SKU name by removing ID suffix after '>'."""
    if '>' in name:
        return name.split('>')[0].strip()
    return name.strip()


class PipelineStatus:
    """Pipeline status constants."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

    ALL = [PENDING, RUNNING, COMPLETED, FAILED]


class Verdict:
    """Verdict constants for product evaluation."""
    APPROVED = "approved"
    REJECTED = "rejected"
    WARNING = "warning"
    UNKNOWN = "unknown"

    ALL = [APPROVED, REJECTED, WARNING, UNKNOWN]