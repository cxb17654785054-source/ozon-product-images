from __future__ import annotations

import re
from statistics import median
from typing import Any


REASON_TRAFFIC_SKU = "traffic_sku"
REASON_ACCESSORY_ONLY = "accessory_only"
REASON_ABNORMAL_LOW_PRICE = "abnormal_low_price"
REASON_BUNDLE_OR_MULTI_PART = "bundle_or_multi_part"
REASON_MISSING_REQUIRED_SPEC = "missing_required_spec"


_TRAFFIC_PATTERNS = (
    r"\b(sample|trial)\b",
    r"引流",
    r"试用",
    r"体验",
)
_ACCESSORY_PATTERNS = (
    r"\b(accessory|spare|replacement)\b",
    r"配件",
    r"替换",
    r"单拍",
    r"赠品",
)
_BUNDLE_PATTERNS = (
    r"\b(bundle|set|kit|combo|pack)\b",
    r"套装",
    r"组合",
    r"套餐",
    r"\d+\s*(件|个|只|pcs|piece)",
)


_TRAFFIC_PATTERNS = (
    r"\b(sample|trial)\b",
    r"\u5f15\u6d41",
    r"\u8bd5\u7528",
    r"\u4f53\u9a8c",
)
_ACCESSORY_PATTERNS = (
    r"\b(accessory|spare|replacement)\b",
    r"\u914d\u4ef6",
    r"\u66ff\u6362",
    r"\u5355\u62cd",
    r"\u8d60\u54c1",
)
_BUNDLE_PATTERNS = (
    r"\b(bundle|set|kit|combo|pack)\b",
    r"\u5957\u88c5",
    r"\u7ec4\u5408",
    r"\u5957\u9910",
    r"\d+\s*(\u4ef6|\u4e2a|\u53ea|pcs|piece)",
)


def _matches_any(text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


def _as_price(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _as_bool(value: Any) -> bool:
    return bool(value) if value is not None else False


def _sku_name(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or value.get("title") or value.get("sku") or "").strip()
    return str(value or "").strip()


def _sku_meta(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def select_standard_sku(
    sku_options: list[Any],
    sku_prices: list[Any] | None = None,
    sku_yinliu_flags: list[Any] | None = None,
    *,
    low_price_ratio: float = 0.55,
) -> dict[str, Any]:
    prices = sku_prices or []
    yinliu_flags = sku_yinliu_flags or []
    indexed: list[dict[str, Any]] = []

    for index, option in enumerate(sku_options or []):
        meta = _sku_meta(option)
        name = _sku_name(option)
        price = _as_price(meta.get("price") if "price" in meta else prices[index] if index < len(prices) else 0)
        indexed.append(
            {
                "index": index,
                "name": name,
                "price": price,
                "is_traffic": _as_bool(meta.get("is_traffic") or (yinliu_flags[index] if index < len(yinliu_flags) else False)),
                "required_specs_present": meta.get("required_specs_present", True),
            }
        )

    positive_prices = [item["price"] for item in indexed if item["price"] > 0]
    median_price = median(positive_prices) if positive_prices else 0

    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for item in indexed:
        reasons: list[str] = []
        name = item["name"]
        if not name or item["price"] <= 0 or item["required_specs_present"] is False:
            reasons.append(REASON_MISSING_REQUIRED_SPEC)
        if item["is_traffic"] or _matches_any(name, _TRAFFIC_PATTERNS):
            reasons.append(REASON_TRAFFIC_SKU)
        if _matches_any(name, _ACCESSORY_PATTERNS):
            reasons.append(REASON_ACCESSORY_ONLY)
        if median_price and item["price"] < median_price * low_price_ratio:
            reasons.append(REASON_ABNORMAL_LOW_PRICE)
        if _matches_any(name, _BUNDLE_PATTERNS):
            reasons.append(REASON_BUNDLE_OR_MULTI_PART)

        sku_record = {
            "index": item["index"],
            "name": name,
            "price": item["price"],
        }
        if reasons:
            rejected.append({**sku_record, "reasons": reasons})
        else:
            accepted.append(sku_record)

    selected = min(accepted, key=lambda item: (item["price"], item["index"])) if accepted else None
    return {
        "selected_standard_sku": selected,
        "rejected_skus": rejected,
    }
