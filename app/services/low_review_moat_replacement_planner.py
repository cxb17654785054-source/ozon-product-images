# -*- coding: utf-8 -*-
"""Build low-review-moat replacement plans from persisted candidate queues."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable
import re

from app.config import settings
from app.services.operator_candidate_queue_reader import read_latest_candidate_queue


HIGH_MOAT_CODES = {"ozon_review_count_above_configured_maximum"}
REVIEW_EVIDENCE_ACTION = "collect_review_rating_evidence"
GENERIC_KEYWORDS = {"низкоконкурентный товар ozon"}
CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
CJK_RE = re.compile(r"[\u3400-\u9fff]")


def _unique_ints(values: Iterable[object]) -> list[int]:
    seen = set()
    result = []
    for value in values:
        if isinstance(value, int) and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _entry_keyword(entry: dict) -> str:
    for key in ("keyword", "keyword_ru", "primary_keyword"):
        value = entry.get(key)
        if value:
            return str(value).strip()
    return ""


def _is_valid_collection_keyword(keyword: str) -> bool:
    normalized = keyword.strip().lower()
    return bool(
        normalized
        and normalized not in GENERIC_KEYWORDS
        and CYRILLIC_RE.search(keyword)
        and not CJK_RE.search(keyword)
    )


def _entries(queue: dict) -> list[dict]:
    result = []
    for group in (queue.get("queues") or {}).values():
        for entry in group or []:
            if isinstance(entry, dict):
                result.append(entry)
    return result


def _review_refill_source_ids(queue: dict, entries_by_id: dict[int, dict]) -> list[int]:
    task_ids = []
    for task in queue.get("top_repair_tasks") or []:
        if task.get("action") == REVIEW_EVIDENCE_ACTION:
            task_ids.extend(task.get("product_ids") or [])

    batch_ids = queue.get("next_batch_product_ids") or []
    candidate_ids = _unique_ints([*batch_ids, *task_ids])
    return [
        product_id
        for product_id in candidate_ids
        if product_id in entries_by_id
        and HIGH_MOAT_CODES.isdisjoint(set(entries_by_id[product_id].get("blocker_codes") or []))
    ]


def _keyword_requirements(source_ids: list[int], entries_by_id: dict[int, dict]) -> list[dict]:
    requirements = []
    for product_id in source_ids:
        entry = entries_by_id[product_id]
        keyword = _entry_keyword(entry)
        requirements.append(
            {
                "product_id": product_id,
                "keyword": keyword,
                "status": "ready_for_real_public_ozon_product_samples"
                if _is_valid_collection_keyword(keyword)
                else "blocked_keyword_missing_or_invalid",
                "blocker_code": None if _is_valid_collection_keyword(keyword) else "keyword_missing_or_invalid",
                "required_public_review_sample_size": settings.ozon_review_risk_public_min_sample_size,
                "target_review_count_max": settings.ozon_review_risk_max_average_review_count,
                "target_rating_min": settings.ozon_review_risk_acceptable_rating_pressure,
                "evidence_source": "audited_public_ozon_product_json",
            }
        )
    return requirements


def build_low_review_moat_replacement_plan(candidate_queue_response: dict) -> dict:
    """Build a local-only plan that replaces high-review-moat candidates."""
    queue = candidate_queue_response.get("candidate_queue") or {}
    entries = _entries(queue)
    entries_by_id = {
        entry["product_id"]: entry
        for entry in entries
        if isinstance(entry.get("product_id"), int)
    }

    replacement_items = []
    for entry in entries:
        blocker_codes = set(entry.get("blocker_codes") or [])
        if HIGH_MOAT_CODES.isdisjoint(blocker_codes):
            continue
        replacement_items.append(
            {
                "product_id": entry.get("product_id"),
                "name": entry.get("name"),
                "action": "replace_candidate",
                "replacement_reason": "high_review_moat",
                "blocker_codes": entry.get("blocker_codes") or [],
                "failed_gates": entry.get("failed_gates") or [],
                "status": "rejected_from_listing_queue",
            }
        )

    candidate_source_ids = _review_refill_source_ids(queue, entries_by_id)
    keyword_requirements = _keyword_requirements(candidate_source_ids, entries_by_id)
    blocked_keyword_requirements = [
        requirement for requirement in keyword_requirements if requirement["blocker_code"] == "keyword_missing_or_invalid"
    ]
    source_ids = [
        requirement["product_id"] for requirement in keyword_requirements if requirement["blocker_code"] is None
    ]
    return {
        "success": True,
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "source_run": candidate_queue_response.get("source_run"),
        "source_report_path": candidate_queue_response.get("source_report_path"),
        "global_blockers": candidate_queue_response.get("global_blockers") or [],
        "replacement_item_count": len(replacement_items),
        "replacement_items": replacement_items,
        "refill_collection_plan": {
            "action": "collect_low_review_moat_candidates",
            "source_product_ids": source_ids,
            "target_review_count_max": settings.ozon_review_risk_max_average_review_count,
            "target_rating_min": settings.ozon_review_risk_acceptable_rating_pressure,
            "required_public_review_sample_size": settings.ozon_review_risk_public_min_sample_size,
            "keyword_requirements": [
                requirement for requirement in keyword_requirements if requirement["blocker_code"] is None
            ],
            "blocked_keyword_requirements": blocked_keyword_requirements,
            "validation_command": (
                "py tools\\run_operator_acceptance.py --output-dir "
                "data\\operator_acceptance\\LOW_REVIEW_MOAT_REPLACEMENT_20260601"
            ),
        },
    }


def read_latest_low_review_moat_replacement_plan(acceptance_dir: Path) -> dict:
    """Read the newest candidate queue and convert it to a low-review replacement plan."""
    queue_response = read_latest_candidate_queue(acceptance_dir)
    return build_low_review_moat_replacement_plan(queue_response)
