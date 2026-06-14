# -*- coding: utf-8 -*-
"""Read-only access to persisted operator candidate queues."""
from __future__ import annotations

import json
from pathlib import Path


class CandidateQueueReadError(Exception):
    """Raised when a persisted candidate queue cannot be read."""

    def __init__(self, code: str, message: str, status_code: int = 404) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _report_sort_key(path: Path) -> tuple[str, float, str]:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        generated_at = ""
    else:
        generated_at = str(report.get("generated_at") or "")
    return (generated_at, path.stat().st_mtime, path.parent.name)


def _product_id(value: object) -> int | None:
    return value if isinstance(value, int) else None


def _first_text(*values: object) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _keyword_from_item(item: dict) -> str:
    package = item.get("operational_package") or {}
    market_evidence = package.get("market_evidence") or {}
    keyword_plan = package.get("keyword_plan") or {}
    search_volume = package.get("ozon_search_volume_evidence") or {}
    competition = package.get("ozon_competition_evidence") or {}
    price_band = package.get("ozon_price_band_evidence") or {}
    review_risk = package.get("ozon_review_risk_evidence") or {}
    content_alignment = package.get("content_keyword_alignment") or {}
    return _first_text(
        market_evidence.get("keyword"),
        keyword_plan.get("primary_keyword"),
        search_volume.get("keyword"),
        competition.get("keyword"),
        price_band.get("keyword"),
        review_risk.get("keyword"),
        content_alignment.get("primary_keyword"),
    )


def _keyword_context(report: dict) -> dict[int, str]:
    result = {}
    for item in report.get("items") or []:
        if not isinstance(item, dict):
            continue
        product_id = _product_id(item.get("product_id"))
        keyword = _keyword_from_item(item)
        if product_id is not None and keyword:
            result[product_id] = keyword
    return result


def _enrich_queue_keywords(queue: dict, keyword_by_product_id: dict[int, str]) -> dict:
    queues = queue.get("queues") or {}
    enriched_queues = {}
    for group_name, entries in queues.items():
        enriched_entries = []
        for entry in entries or []:
            if not isinstance(entry, dict):
                enriched_entries.append(entry)
                continue
            product_id = _product_id(entry.get("product_id"))
            keyword = _first_text(entry.get("keyword"), keyword_by_product_id.get(product_id))
            enriched = dict(entry)
            if keyword:
                enriched["keyword"] = keyword
            enriched_entries.append(enriched)
        enriched_queues[group_name] = enriched_entries
    return {**queue, "queues": enriched_queues}


def read_latest_candidate_queue(acceptance_dir: Path) -> dict:
    """Read the newest persisted operator acceptance candidate_queue artifact."""
    if not acceptance_dir.exists():
        raise CandidateQueueReadError(
            code="acceptance_artifacts_not_found",
            message="Operator acceptance artifact directory does not exist.",
        )

    report_paths = sorted(
        acceptance_dir.glob("*/operator_acceptance_report.json"),
        key=_report_sort_key,
        reverse=True,
    )
    if not report_paths:
        raise CandidateQueueReadError(
            code="acceptance_report_not_found",
            message="No operator_acceptance_report.json files were found.",
        )

    latest_path = report_paths[0]
    try:
        report = json.loads(latest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CandidateQueueReadError(
            code="acceptance_report_invalid_json",
            message=f"Invalid JSON in {latest_path}.",
            status_code=500,
        ) from exc

    queue = report.get("candidate_queue")
    if not isinstance(queue, dict):
        raise CandidateQueueReadError(
            code="candidate_queue_missing",
            message=f"candidate_queue is missing in {latest_path}.",
            status_code=409,
        )
    queue = _enrich_queue_keywords(queue, _keyword_context(report))

    return {
        "success": True,
        "read_only": True,
        "ozon_write_performed": False,
        "source_run": latest_path.parent.name,
        "source_report_path": str(latest_path),
        "generated_at": report.get("generated_at"),
        "sample_count": report.get("sample_count"),
        "ready_for_guarded_dry_run_count": report.get("ready_for_guarded_dry_run_count"),
        "global_blockers": report.get("global_blockers") or [],
        "candidate_queue": queue,
    }
