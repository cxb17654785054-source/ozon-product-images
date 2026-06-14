# -*- coding: utf-8 -*-
"""Run a read-only vision adapter for semiauto 1688 detail-image facts."""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.validate_semiauto_ai_fact_findings import (
    DEFAULT_OUTPUT_PATH as DEFAULT_VALIDATION_OUTPUT_PATH,
    DEFAULT_PACKETS_PATH,
    DEFAULT_REPAIR_INPUT_OUTPUT_PATH,
    validate_semiauto_ai_fact_findings,
)

DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
DEFAULT_QUEUE_PATH = DEFAULT_REPORT_DIR / "semiauto_detail_image_ocr_queue.json"
DEFAULT_FINDINGS_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_findings.json"
DEFAULT_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_detail_image_vision_analysis_report.json"
PROVIDER_ENV = "SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER"
API_KEY_ENV = "SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY"
BASE_URL_ENV = "SEMIAUTO_DETAIL_IMAGE_VISION_BASE_URL"
MODEL_ENV = "SEMIAUTO_DETAIL_IMAGE_VISION_MODEL"
DEFAULT_BASE_URL = "https://api.minimaxi.com/v1"
DEFAULT_MODEL = "MiniMax-M3"
MINIMAX_IMAGE_CAPABLE_MODELS = {"MiniMax-M3"}
DEFAULT_HTTP_TIMEOUT_SECONDS = 60
ALLOWED_FIELDS = {"weight_g", "min_order", "length_cm", "width_cm", "height_cm"}
SAFETY_FLAGS = {
    "read_only": True,
    "local_db_write_performed": False,
    "ai_api_called": False,
    "ocr_api_called": False,
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "account_write_performed": False,
    "final_upload_performed": False,
    "api_key_or_cookie_read": False,
    "seller_backend_browsed": False,
}
HttpPost = Callable[[str, dict[str, Any], dict[str, str], int], dict[str, Any]]
MINIMAX_GLOBAL_API_KEY_ENV = "MINIMAX_API_KEY"
MINIMAX_AUTH_ERROR_MARKERS = (
    "HTTP 401",
    "authorized_error",
    "invalid api key",
    "Please carry the API secret key",
    "login fail",
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"queue_count": 0, "queue_product_ids": [], "items": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("detail image vision queue must contain a JSON object")
    return data


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout_seconds: int) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"vision provider HTTP {exc.code}: {body[:500]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"vision provider request failed: {exc.reason}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise RuntimeError("vision provider request failed: timed out") from exc
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("vision provider response must be a JSON object")
    return data


def _queue_items(
    queue_report: dict[str, Any],
    limit: int | None,
    images_per_product: int | None,
    product_ids: set[int] | None = None,
) -> list[dict[str, Any]]:
    items = queue_report.get("items") or []
    selected: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("product_id"), int):
            continue
        if product_ids is not None and int(item["product_id"]) not in product_ids:
            continue
        image_urls = [
            url.strip()
            for url in item.get("image_urls") or []
            if isinstance(url, str) and url.strip()
        ]
        if images_per_product is not None:
            image_urls = image_urls[: max(images_per_product, 0)]
        selected.append({**item, "image_urls": image_urls})
    if limit is not None:
        selected = selected[: max(limit, 0)]
    return selected


def _normalize_json_content(content: str) -> str:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    if text.startswith("{"):
        return text
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return text[start : end + 1]
    return text


def _extract_content_json(provider_response: dict[str, Any]) -> dict[str, Any]:
    choices = provider_response.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("vision provider response missing choices")
    first = choices[0]
    if not isinstance(first, dict):
        raise ValueError("vision provider choice must be an object")
    message = first.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise ValueError("vision provider response missing message.content")
    parsed = json.loads(_normalize_json_content(content))
    if not isinstance(parsed, dict) or not isinstance(parsed.get("findings"), list):
        raise ValueError("vision provider JSON must contain findings[]")
    return parsed


def _prompt_for_image(item: dict[str, Any], image_url: str) -> list[dict[str, Any]]:
    product_id = item["product_id"]
    system_prompt = (
        "You inspect Chinese 1688 product detail images for a local Ozon semiauto workflow. Return only JSON. "
        "Find logistics or specification facts visible in the image: size charts, arrows with CM labels, "
        "package size, product size, gross/net weight, or minimum order text such as 起批/起订. "
        "Allowed fields are weight_g, min_order, length_cm, width_cm, height_cm. "
        "Map 长/长度/直径/largest horizontal size to length_cm, 宽/宽度/diameter/second horizontal size to width_cm, "
        "高/高度/厚度/vertical size to height_cm only when the image clearly supports it. "
        "Capacity such as ml/l is not a dimension. Do not report material, color, capacity, price, or marketing claims. "
        "Do not invent facts. If this image has no allowed fact, return {\"findings\": []}. "
        "Every finding must preserve source_image exactly as provided."
    )
    user_text = {
        "task": "extract source-bound logistics facts from this 1688 detail image",
        "product_id": product_id,
        "product_name": item.get("name") or "",
        "missing_facts": item.get("missing_facts") or [],
        "source_image": image_url,
        "important": [
            "Read Chinese text inside the image, not only the URL.",
            "Prefer explicit values from specification tables and dimension arrows.",
            "Use source_note to quote the visible Chinese/number evidence, for example 尺寸: 24CM or 重量(g): 125.",
            "Return an empty findings array only if no allowed dimension/weight/min-order fact is visible.",
        ],
        "output_contract": {
            "findings": [
                {
                    "product_id": product_id,
                    "field": "weight_g|min_order|length_cm|width_cm|height_cm",
                    "value": "positive number",
                    "unit": "g|pcs|cm",
                    "confidence": "0..1",
                    "source_type": "detail_image_ocr",
                    "source_note": "visible text or visual measurement evidence",
                    "source_image": image_url,
                }
            ]
        },
    }
    return [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": json.dumps(user_text, ensure_ascii=False)},
                {"type": "image_url", "image_url": {"url": image_url, "detail": "high"}},
            ],
        },
    ]


def _normalize_finding(finding: dict[str, Any], product_id: int, source_image: str) -> dict[str, Any] | None:
    if finding.get("field") not in ALLOWED_FIELDS:
        return None
    if finding.get("product_id") != product_id:
        return None
    if str(finding.get("source_image") or "").strip() != source_image:
        return None
    normalized = {
        "product_id": product_id,
        "field": finding.get("field"),
        "value": finding.get("value"),
        "unit": str(finding.get("unit") or "").strip(),
        "confidence": finding.get("confidence"),
        "source_type": "detail_image_ocr",
        "source_note": str(finding.get("source_note") or "").strip(),
        "source_image": source_image,
    }
    return normalized


def _call_minimax_vision(
    *,
    base_url: str,
    model: str,
    api_key: str,
    items: list[dict[str, Any]],
    http_post: HttpPost,
    timeout_seconds: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    findings: list[dict[str, Any]] = []
    image_results: list[dict[str, Any]] = []
    for item in items:
        product_id = int(item["product_id"])
        for image_url in item.get("image_urls") or []:
            payload = {
                "model": model,
                "messages": _prompt_for_image(item, image_url),
                "temperature": 0,
                "thinking": {"type": "disabled"},
                "max_completion_tokens": 1200,
            }
            try:
                response = http_post(endpoint, payload, headers, timeout_seconds)
                parsed = _extract_content_json(response)
                raw_findings = [entry for entry in parsed["findings"] if isinstance(entry, dict)]
                image_findings = [
                    normalized
                    for entry in raw_findings
                    if (normalized := _normalize_finding(entry, product_id, image_url)) is not None
                ]
                findings.extend(image_findings)
                image_results.append(
                    {
                        "product_id": product_id,
                        "source_image": image_url,
                        "status": "completed",
                        "raw_finding_count": len(raw_findings),
                        "accepted_for_validator_count": len(image_findings),
                        "raw_fields": [
                            entry.get("field")
                            for entry in raw_findings
                            if isinstance(entry, dict) and entry.get("field")
                        ],
                    }
                )
            except (json.JSONDecodeError, ValueError) as exc:
                image_results.append(
                    {
                        "product_id": product_id,
                        "source_image": image_url,
                        "status": "vision_response_invalid",
                        "error": str(exc),
                    }
                )
            except RuntimeError as exc:
                image_results.append(
                    {
                        "product_id": product_id,
                        "source_image": image_url,
                        "status": "vision_provider_error",
                        "error": str(exc),
                    }
                )
    return findings, image_results


def _minimax_api_key_candidates() -> list[tuple[str, str]]:
    seen: set[str] = set()
    candidates: list[tuple[str, str]] = []
    for env_name in (API_KEY_ENV, MINIMAX_GLOBAL_API_KEY_ENV):
        value = os.environ.get(env_name, "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        candidates.append((env_name, value))
    return candidates


def _is_minimax_auth_error_result(result: dict[str, Any]) -> bool:
    if result.get("status") != "vision_provider_error":
        return False
    error = str(result.get("error") or "")
    return any(marker in error for marker in MINIMAX_AUTH_ERROR_MARKERS)


def _completed_image_result_count(image_results: list[dict[str, Any]]) -> int:
    return sum(1 for item in image_results if item.get("status") == "completed")


def _all_image_results_failed_from_auth(image_results: list[dict[str, Any]]) -> bool:
    return bool(image_results) and all(_is_minimax_auth_error_result(item) for item in image_results)


def _call_minimax_vision_with_key_fallback(
    *,
    base_url: str,
    model: str,
    api_key_candidates: list[tuple[str, str]],
    items: list[dict[str, Any]],
    http_post: HttpPost,
    timeout_seconds: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None, list[str]]:
    auth_failed_api_key_envs: list[str] = []
    last_findings: list[dict[str, Any]] = []
    last_image_results: list[dict[str, Any]] = []
    last_api_key_env: str | None = None

    for index, (api_key_env, api_key) in enumerate(api_key_candidates):
        findings, image_results = _call_minimax_vision(
            base_url=base_url,
            model=model,
            api_key=api_key,
            items=items,
            http_post=http_post,
            timeout_seconds=timeout_seconds,
        )
        last_findings = findings
        last_image_results = image_results
        last_api_key_env = api_key_env
        if (
            _completed_image_result_count(image_results) == 0
            and _all_image_results_failed_from_auth(image_results)
            and index + 1 < len(api_key_candidates)
        ):
            auth_failed_api_key_envs.append(api_key_env)
            continue
        break

    return last_findings, last_image_results, last_api_key_env, auth_failed_api_key_envs


def run_semiauto_detail_image_vision_analysis(
    *,
    queue_path: Path = DEFAULT_QUEUE_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    findings_path: Path = DEFAULT_FINDINGS_PATH,
    packets_path: Path = DEFAULT_PACKETS_PATH,
    validation_output_path: Path = DEFAULT_VALIDATION_OUTPUT_PATH,
    repair_input_output_path: Path = DEFAULT_REPAIR_INPUT_OUTPUT_PATH,
    limit: int | None = None,
    images_per_product: int | None = None,
    http_post: HttpPost = _http_post_json,
    timeout_seconds: int = DEFAULT_HTTP_TIMEOUT_SECONDS,
    run_validation: bool = True,
    product_ids: set[int] | None = None,
) -> dict[str, Any]:
    """Run configured detail-image vision analysis and pass findings through the validator."""
    queue_report = _read_json(queue_path)
    provider = os.environ.get(PROVIDER_ENV, "").strip().lower()
    api_key_candidates = _minimax_api_key_candidates()
    if not provider and api_key_candidates:
        provider = "minimax"
    base_url = os.environ.get(BASE_URL_ENV, "").strip() or DEFAULT_BASE_URL
    model = os.environ.get(MODEL_ENV, "").strip() or DEFAULT_MODEL
    selected_items = _queue_items(queue_report, limit, images_per_product, product_ids)
    safety_flags = dict(SAFETY_FLAGS)
    status = "vision_analysis_completed"
    blocker = None
    findings_written = False
    analysis_performed = False
    image_results: list[dict[str, Any]] = []
    validation_report = None
    api_key_env_used = api_key_candidates[0][0] if api_key_candidates else None
    auth_failed_api_key_envs: list[str] = []

    if not provider or not api_key_candidates:
        status = "vision_not_configured"
        blocker = f"{PROVIDER_ENV}=minimax and {API_KEY_ENV} or {MINIMAX_GLOBAL_API_KEY_ENV} are required for real detail-image vision analysis"
    elif provider != "minimax":
        status = "vision_provider_unsupported"
        blocker = "only SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER=minimax is implemented"
    elif model not in MINIMAX_IMAGE_CAPABLE_MODELS:
        status = "vision_model_unsupported_for_images"
        blocker = "MiniMax detail-image analysis requires MiniMax-M3; M2.x models do not support image input"
    elif not selected_items:
        status = "no_detail_image_items_to_analyze"
        blocker = "no detail-image queue items were selected"
    else:
        findings, image_results, api_key_env_used, auth_failed_api_key_envs = _call_minimax_vision_with_key_fallback(
            base_url=base_url,
            model=model,
            api_key_candidates=api_key_candidates,
            items=selected_items,
            http_post=http_post,
            timeout_seconds=timeout_seconds,
        )
        safety_flags["ai_api_called"] = True
        completed_count = _completed_image_result_count(image_results)
        if completed_count == 0:
            if any(item.get("status") == "vision_provider_error" for item in image_results):
                status = "vision_provider_error"
                blocker = "all selected images failed at the vision provider request layer"
            else:
                status = "vision_response_invalid"
                blocker = "all selected images returned invalid vision JSON"
        else:
            _write_json_atomic(
                findings_path,
                {
                    "generated_at": _utc_now(),
                    "source": str(queue_path),
                    "findings": findings,
                    "rule": "vision_findings_must_preserve_queue_product_and_source_image",
                    "rule_plain_zh": "看图模型只能提交带 source_image 的事实建议；后面还要过 validator。",
                    "safety_flags": safety_flags,
                },
            )
            findings_written = True
            analysis_performed = True
            if run_validation:
                validation_report = validate_semiauto_ai_fact_findings(
                    packets_path=packets_path,
                    findings_path=findings_path,
                    output_path=validation_output_path,
                    repair_input_output_path=repair_input_output_path,
                )
        if completed_count > 0 and any(item.get("status") != "completed" for item in image_results):
            status = "vision_analysis_completed_with_image_errors"
            blocker = "one or more images failed and were skipped"

    report = {
        "generated_at": _utc_now(),
        "status": status,
        "provider": provider or None,
        "provider_env": PROVIDER_ENV,
        "base_url_env": BASE_URL_ENV,
        "base_url_configured": bool(os.environ.get(BASE_URL_ENV, "").strip()),
        "model_env": MODEL_ENV,
        "model": model,
        "api_key_env": API_KEY_ENV,
        "api_key_env_used": api_key_env_used,
        "api_key_fallback_attempted": bool(auth_failed_api_key_envs),
        "auth_failed_api_key_envs": auth_failed_api_key_envs,
        "api_key_configured": bool(api_key_candidates),
        "queue_path": str(queue_path),
        "findings_path": str(findings_path),
        "validation_output_path": str(validation_output_path) if run_validation else None,
        "repair_input_output_path": str(repair_input_output_path) if run_validation else None,
        "queue_count": int(queue_report.get("queue_count") or 0),
        "queue_product_ids": queue_report.get("queue_product_ids") or [],
        "selected_item_count": len(selected_items),
        "selected_product_ids": [int(item["product_id"]) for item in selected_items],
        "selected_image_count": sum(len(item.get("image_urls") or []) for item in selected_items),
        "image_results": image_results,
        "findings_written": findings_written,
        "analysis_performed": analysis_performed,
        "validator_status": validation_report.get("status") if validation_report else None,
        "validator_accepted_count": validation_report.get("accepted_count") if validation_report else None,
        "validator_rejected_count": validation_report.get("rejected_count") if validation_report else None,
        "blocker": blocker,
        "rule": "detail_image_vision_before_audited_repair",
        "rule_plain_zh": (
            "详情图事实优先走看图模型：它能理解图片里的箭头、表格和商品结构；OCR 只作为后备。"
            "模型结果不直接写库，必须先经过 validator。"
        ),
        "safety_flags": safety_flags,
        "next_step": "inspect validator report, then run audited repair only for accepted findings",
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run safe detail-image vision analysis for semiauto intake.")
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--findings", type=Path, default=DEFAULT_FINDINGS_PATH)
    parser.add_argument("--packets", type=Path, default=DEFAULT_PACKETS_PATH)
    parser.add_argument("--validation-output", type=Path, default=DEFAULT_VALIDATION_OUTPUT_PATH)
    parser.add_argument("--repair-input-output", type=Path, default=DEFAULT_REPAIR_INPUT_OUTPUT_PATH)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--images-per-product", type=int, default=None)
    parser.add_argument("--product-id", type=int, action="append", dest="product_ids", default=None)
    parser.add_argument("--timeout-seconds", type=int, default=DEFAULT_HTTP_TIMEOUT_SECONDS)
    parser.add_argument("--no-validation", action="store_true")
    args = parser.parse_args()
    report = run_semiauto_detail_image_vision_analysis(
        queue_path=args.queue,
        output_path=args.output,
        findings_path=args.findings,
        packets_path=args.packets,
        validation_output_path=args.validation_output,
        repair_input_output_path=args.repair_input_output,
        limit=args.limit,
        images_per_product=args.images_per_product,
        timeout_seconds=args.timeout_seconds,
        run_validation=not args.no_validation,
        product_ids=set(args.product_ids) if args.product_ids else None,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "selected_item_count": report["selected_item_count"],
                "selected_product_ids": report["selected_product_ids"],
                "selected_image_count": report["selected_image_count"],
                "analysis_performed": report["analysis_performed"],
                "findings_written": report["findings_written"],
                "validator_status": report["validator_status"],
                "validator_accepted_count": report["validator_accepted_count"],
                "validator_rejected_count": report["validator_rejected_count"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
