# -*- coding: utf-8 -*-
"""Run the local semiauto AI/OCR fact analysis adapter safely."""
from __future__ import annotations

import argparse
import json
import os
import socket
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
DEFAULT_PACKETS_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_extraction_packets.json"
DEFAULT_FINDINGS_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_findings.json"
DEFAULT_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_analysis_report.json"
PROVIDER_ENV = "SEMIAUTO_AI_FACT_PROVIDER"
API_KEY_ENV = "SEMIAUTO_AI_FACT_API_KEY"
BASE_URL_ENV = "SEMIAUTO_AI_FACT_BASE_URL"
MODEL_ENV = "SEMIAUTO_AI_FACT_MODEL"
DEFAULT_HTTP_TIMEOUT_SECONDS = 60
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


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"packet_count": 0, "packet_product_ids": [], "packets": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("AI fact packet file must contain a JSON object")
    return data


def _packet_product_ids(packet_report: dict[str, Any]) -> list[int]:
    product_ids = packet_report.get("packet_product_ids")
    if isinstance(product_ids, list):
        return [int(item) for item in product_ids if isinstance(item, int)]
    packets = packet_report.get("packets")
    if not isinstance(packets, list):
        return []
    result: list[int] = []
    for packet in packets:
        if isinstance(packet, dict) and isinstance(packet.get("product_id"), int):
            result.append(int(packet["product_id"]))
    return result


def _packet_count(packet_report: dict[str, Any]) -> int:
    value = packet_report.get("packet_count")
    if isinstance(value, int) and value >= 0:
        return value
    packets = packet_report.get("packets")
    return len(packets) if isinstance(packets, list) else 0


def _select_packets(packet_report: dict[str, Any], limit: int | None) -> list[dict[str, Any]]:
    packets = packet_report.get("packets")
    if not isinstance(packets, list):
        return []
    selected = [packet for packet in packets if isinstance(packet, dict)]
    if limit is not None:
        selected = selected[: max(limit, 0)]
    return selected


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
        raise RuntimeError(f"AI provider HTTP {exc.code}: {body[:500]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"AI provider request failed: {exc.reason}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise RuntimeError("AI provider request failed: timed out") from exc
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("AI provider response must be a JSON object")
    return data


def _messages_for_packet(packet: dict[str, Any]) -> list[dict[str, str]]:
    system_prompt = (
        "You extract audited logistics facts from 1688 product evidence for an Ozon semi-auto workflow. "
        "Return only JSON. Do not invent missing facts. This is a text-only model: do not OCR images and do not "
        "claim detail_image_ocr unless OCR text is already present in the packet. Allowed fields are weight_g, "
        "min_order, length_cm, width_cm, height_cm. Every finding must include product_id, field, value, unit, "
        "confidence, source_type, source_note. Allowed source_type values are page_html, api_data, sku_snapshot, "
        "detail_image_ocr, audited_manual_review. Do not use default weight_g=500, default min_order=1, unrelated "
        "page numbers, prices, quantities, or capacity terms like ml/l as dimensions."
    )
    user_prompt = {
        "task": "extract factual findings from this packet",
        "output_contract": {
            "findings": [
                {
                    "product_id": "integer",
                    "field": "weight_g|min_order|length_cm|width_cm|height_cm",
                    "value": "positive number",
                    "unit": "g|pcs|cm",
                    "confidence": "0..1",
                    "source_type": "page_html|api_data|sku_snapshot|detail_image_ocr|audited_manual_review",
                    "source_note": "short exact evidence note with original words/numbers",
                }
            ]
        },
        "packet": packet,
    }
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
    ]


def _extract_content_json(provider_response: dict[str, Any]) -> dict[str, Any]:
    choices = provider_response.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("AI provider response missing choices")
    first = choices[0]
    if not isinstance(first, dict):
        raise ValueError("AI provider choice must be an object")
    message = first.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise ValueError("AI provider response missing message.content")
    parsed = json.loads(_normalize_json_content(content))
    if not isinstance(parsed, dict):
        raise ValueError("AI provider message.content must contain a JSON object")
    findings = parsed.get("findings")
    if not isinstance(findings, list):
        raise ValueError("AI provider JSON must contain findings[]")
    return parsed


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


def _call_openai_compatible(
    *,
    base_url: str,
    model: str,
    api_key: str,
    packets: list[dict[str, Any]],
    http_post: HttpPost,
    timeout_seconds: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    findings: list[dict[str, Any]] = []
    packet_results: list[dict[str, Any]] = []
    for packet in packets:
        product_id = packet.get("product_id")
        payload = {
            "model": model,
            "messages": _messages_for_packet(packet),
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        try:
            try:
                response = http_post(endpoint, payload, headers, timeout_seconds)
            except RuntimeError as exc:
                message = str(exc)
                if "response_format" not in message.lower():
                    raise
                payload.pop("response_format", None)
                response = http_post(endpoint, payload, headers, timeout_seconds)
            parsed = _extract_content_json(response)
            packet_findings = [item for item in parsed["findings"] if isinstance(item, dict)]
            findings.extend(packet_findings)
            packet_results.append(
                {
                    "product_id": product_id,
                    "finding_count": len(packet_findings),
                    "status": "completed",
                }
            )
        except (json.JSONDecodeError, ValueError) as exc:
            packet_results.append(
                {
                    "product_id": product_id,
                    "finding_count": 0,
                    "status": "ai_response_invalid",
                    "error": str(exc),
                }
            )
        except RuntimeError as exc:
            packet_results.append(
                {
                    "product_id": product_id,
                    "finding_count": 0,
                    "status": "ai_provider_error",
                    "error": str(exc),
                }
            )
    return findings, packet_results


def run_semiauto_ai_fact_analysis(
    *,
    packets_path: Path = DEFAULT_PACKETS_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    findings_path: Path = DEFAULT_FINDINGS_PATH,
    write_empty_findings: bool = False,
    limit: int | None = None,
    http_post: HttpPost = _http_post_json,
    timeout_seconds: int = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Run configured text-model fact analysis and write findings for validator intake."""
    packet_report = _read_json(packets_path)
    provider = os.environ.get(PROVIDER_ENV, "").strip().lower()
    api_key_configured = bool(os.environ.get(API_KEY_ENV, "").strip())
    api_key = os.environ.get(API_KEY_ENV, "").strip()
    base_url = os.environ.get(BASE_URL_ENV, "").strip()
    model = os.environ.get(MODEL_ENV, "").strip()
    selected_packets = _select_packets(packet_report, limit)
    findings_written = False
    analysis_performed = False
    packet_results: list[dict[str, Any]] = []
    blocker = None
    status = "analysis_completed"
    safety_flags = dict(SAFETY_FLAGS)

    if write_empty_findings:
        _write_json_atomic(findings_path, {"findings": []})
        findings_written = True

    if not provider or not api_key_configured:
        status = "ai_not_configured"
        blocker = "SEMIAUTO_AI_FACT_PROVIDER and SEMIAUTO_AI_FACT_API_KEY are required for real AI/OCR analysis"
    elif provider != "openai_compatible":
        status = "ai_provider_unsupported"
        blocker = "only SEMIAUTO_AI_FACT_PROVIDER=openai_compatible is implemented"
    elif not base_url or not model:
        status = "ai_not_configured"
        blocker = "SEMIAUTO_AI_FACT_BASE_URL and SEMIAUTO_AI_FACT_MODEL are required for openai_compatible"
    elif not selected_packets:
        status = "no_packets_to_analyze"
        blocker = "no AI fact extraction packets were selected"
    else:
        try:
            findings, packet_results = _call_openai_compatible(
                base_url=base_url,
                model=model,
                api_key=api_key,
                packets=selected_packets,
                http_post=http_post,
                timeout_seconds=timeout_seconds,
            )
            safety_flags["ai_api_called"] = True
            completed_count = sum(1 for item in packet_results if item.get("status") == "completed")
            if completed_count == 0:
                if any(item.get("status") == "ai_provider_error" for item in packet_results):
                    status = "ai_provider_error"
                    blocker = "all selected packets failed at the AI provider request layer"
                else:
                    status = "ai_response_invalid"
                    blocker = "all selected packets returned invalid AI JSON"
            else:
                _write_json_atomic(findings_path, {"findings": findings})
                findings_written = True
                analysis_performed = True
            if completed_count > 0 and any(item.get("status") != "completed" for item in packet_results):
                status = "analysis_completed_with_packet_errors"
                failed_statuses = sorted(
                    {
                        str(item.get("status"))
                        for item in packet_results
                        if item.get("status") != "completed"
                    }
                )
                blocker = f"one or more packets failed and were skipped: {', '.join(failed_statuses)}"
        except (json.JSONDecodeError, ValueError) as exc:
            status = "ai_response_invalid"
            blocker = str(exc)
            safety_flags["ai_api_called"] = True
        except RuntimeError as exc:
            status = "ai_provider_error"
            blocker = str(exc)
            safety_flags["ai_api_called"] = True

    report = {
        "generated_at": _utc_now(),
        "status": status,
        "provider": provider or None,
        "provider_env": PROVIDER_ENV,
        "base_url_env": BASE_URL_ENV,
        "model_env": MODEL_ENV,
        "base_url_configured": bool(base_url),
        "model": model or None,
        "api_key_env": API_KEY_ENV,
        "api_key_configured": api_key_configured,
        "packets_path": str(packets_path),
        "findings_path": str(findings_path),
        "packet_count": _packet_count(packet_report),
        "packet_product_ids": _packet_product_ids(packet_report),
        "selected_packet_count": len(selected_packets),
        "selected_product_ids": [
            int(packet["product_id"])
            for packet in selected_packets
            if isinstance(packet.get("product_id"), int)
        ],
        "packet_results": packet_results,
        "findings_written": findings_written,
        "analysis_performed": analysis_performed,
        "blocker": blocker,
        "rule": "ai_ocr_adapter_must_be_explicitly_configured_and_validated_before_repair",
        "rule_plain_zh": (
            "这里接的是文本 AI 事实抽取：它只能看已采集的文字/API/SKU 证据并生成 findings；"
            "不会 OCR 图片、不会写数据库，也不会碰 Ozon。findings 后面还必须过 validator。"
        ),
        "safety_flags": safety_flags,
        "next_step": "run validate_semiauto_ai_fact_findings.py, then inspect accepted/rejected findings",
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run safe semiauto AI/OCR fact analysis adapter.")
    parser.add_argument("--packets", type=Path, default=DEFAULT_PACKETS_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--findings", type=Path, default=DEFAULT_FINDINGS_PATH)
    parser.add_argument(
        "--write-empty-findings",
        action="store_true",
        help="Write an empty findings file so the validator can run cleanly before AI is configured.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit selected packets for a small provider smoke test.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=DEFAULT_HTTP_TIMEOUT_SECONDS,
        help="HTTP timeout for each AI provider request.",
    )
    args = parser.parse_args()
    report = run_semiauto_ai_fact_analysis(
        packets_path=args.packets,
        output_path=args.output,
        findings_path=args.findings,
        write_empty_findings=args.write_empty_findings,
        limit=args.limit,
        timeout_seconds=args.timeout_seconds,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "packet_count": report["packet_count"],
                "packet_product_ids": report["packet_product_ids"],
                "selected_packet_count": report["selected_packet_count"],
                "selected_product_ids": report["selected_product_ids"],
                "analysis_performed": report["analysis_performed"],
                "findings_written": report["findings_written"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
