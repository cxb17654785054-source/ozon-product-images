# -*- coding: utf-8 -*-
"""Build read-only repair plans from persisted operator candidate queues."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from app.services.operator_candidate_queue_reader import read_latest_candidate_queue


ACTION_REQUIREMENTS = {
    "collect_review_rating_evidence": [
        "真实 Ozon /product/ URL",
        "每个样本的正数 rating",
        "每个样本的正整数 review_count",
        "scraped_at 抓取时间",
        "至少 3 个唯一商品样本",
    ],
    "repair_content_keyword_alignment": [
        "已验证俄文关键词",
        "包含关键词的俄文标题",
        "包含关键词的俄文描述",
        "无中文残留、价格、折扣、联系方式",
    ],
    "repair_price_band": [
        "Ozon Seller market_avg_price",
        "本地 sell_price_rub",
        "价格带阈值配置",
    ],
    "repair_profit_model": [
        "采购成本",
        "物流成本",
        "佣金率",
        "退货损耗率",
        "汇损与包装成本",
    ],
    "repair_logistics_facts": [
        "重量",
        "长宽高",
        "物流费",
    ],
    "repair_content_compliance": [
        "俄文标题",
        "俄文描述",
        "事实型卖点",
        "图片 prompt 合规检查",
    ],
    "operator_manual_review": [
        "人工复核阻断 gate",
        "补齐缺失证据后重新运行 DB-only acceptance",
    ],
}


BLOCKER_ACTIONS = {
    "ozon_review_count_missing": "collect_review_rating_evidence",
    "ozon_rating_missing": "collect_review_rating_evidence",
    "risk_score_review_evidence_gap": "collect_review_rating_evidence",
    "content_difficulty_keyword_alignment_failed": "repair_content_keyword_alignment",
    "ozon_price_below_configured_market_band": "repair_price_band",
    "ozon_price_above_configured_market_band": "repair_price_band",
    "ozon_sell_price_missing": "repair_price_band",
    "profit_model_sell_price_missing": "repair_profit_model",
    "profit_model_logistics_cost_missing": "repair_profit_model",
    "profit_model_profit_below_configured_minimum": "repair_profit_model",
    "profit_model_margin_below_configured_minimum": "repair_profit_model",
    "risk_score_logistics_risk": "repair_logistics_facts",
    "content_difficulty_compliance_failed": "repair_content_compliance",
    "risk_score_compliance_blockers": "repair_content_compliance",
}


FAILED_GATE_ACTIONS = {
    "content_keyword_alignment": "repair_content_keyword_alignment",
    "ozon_price_band": "repair_price_band",
    "profit": "repair_profit_model",
    "profit_model": "repair_profit_model",
    "logistics": "repair_logistics_facts",
    "content": "repair_content_compliance",
    "image_plan": "repair_content_compliance",
    "compliance": "repair_content_compliance",
}


def _unique(values: Iterable[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _actions_for_entry(entry: dict) -> list[str]:
    suggestion_actions = [
        str(item.get("action") or "")
        for item in entry.get("repair_suggestions") or []
        if isinstance(item, dict)
    ]
    blocker_actions = [
        BLOCKER_ACTIONS[code]
        for code in entry.get("blocker_codes") or []
        if code in BLOCKER_ACTIONS
    ]
    gate_actions = [
        FAILED_GATE_ACTIONS[gate]
        for gate in entry.get("failed_gates") or []
        if gate in FAILED_GATE_ACTIONS
    ]
    actions = _unique([*suggestion_actions, *blocker_actions, *gate_actions])
    return actions or ["operator_manual_review"]


def _entries_by_product_id(queue: dict) -> dict[int, dict]:
    entries: dict[int, dict] = {}
    for group in (queue.get("queues") or {}).values():
        for entry in group or []:
            product_id = entry.get("product_id")
            if isinstance(product_id, int):
                entries[product_id] = entry
    return entries


def build_candidate_repair_plan(candidate_queue_response: dict) -> dict:
    """Build an auditable, read-only repair plan from a candidate queue response."""
    queue = candidate_queue_response.get("candidate_queue") or {}
    entries = _entries_by_product_id(queue)
    next_batch_ids = [
        product_id
        for product_id in queue.get("next_batch_product_ids") or []
        if isinstance(product_id, int)
    ]

    repair_items = []
    for product_id in next_batch_ids:
        entry = entries.get(product_id)
        if not entry:
            continue
        actions = _actions_for_entry(entry)
        repair_items.append(
            {
                "product_id": product_id,
                "name": entry.get("name"),
                "recommendation": entry.get("recommendation"),
                "confidence_score": entry.get("confidence_score") or 0,
                "risk_score": entry.get("risk_score") or 0,
                "failed_gates": entry.get("failed_gates") or [],
                "blocker_codes": entry.get("blocker_codes") or [],
                "repair_actions": [
                    {
                        "action": action,
                        "required_evidence": ACTION_REQUIREMENTS[action],
                        "write_scope": "local_plan_only",
                    }
                    for action in actions
                ],
                "status": "blocked_until_real_evidence_is_imported",
            }
        )

    return {
        "success": True,
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "source_run": candidate_queue_response.get("source_run"),
        "source_report_path": candidate_queue_response.get("source_report_path"),
        "global_blockers": candidate_queue_response.get("global_blockers") or [],
        "top_repair_tasks": queue.get("top_repair_tasks") or [],
        "next_batch_product_ids": next_batch_ids,
        "repair_item_count": len(repair_items),
        "repair_items": repair_items,
    }


def read_latest_candidate_repair_plan(acceptance_dir: Path) -> dict:
    """Read the newest candidate queue and convert it to a repair plan."""
    queue_response = read_latest_candidate_queue(acceptance_dir)
    return build_candidate_repair_plan(queue_response)
