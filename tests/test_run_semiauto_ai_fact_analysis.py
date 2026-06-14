# -*- coding: utf-8 -*-
"""Tests for the semiauto AI/OCR fact analysis adapter."""
from __future__ import annotations

import json
from pathlib import Path

from tools.run_semiauto_ai_fact_analysis import run_semiauto_ai_fact_analysis


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_reports_ai_not_configured_without_calling_or_writing_findings(tmp_path, monkeypatch):
    packets_path = tmp_path / "packets.json"
    findings_path = tmp_path / "findings.json"
    report_path = tmp_path / "analysis_report.json"
    _write_json(
        packets_path,
        {
            "packet_count": 2,
            "packet_product_ids": [15, 16],
            "packets": [{"product_id": 15}, {"product_id": 16}],
        },
    )
    monkeypatch.delenv("SEMIAUTO_AI_FACT_PROVIDER", raising=False)
    monkeypatch.delenv("SEMIAUTO_AI_FACT_API_KEY", raising=False)

    report = run_semiauto_ai_fact_analysis(
        packets_path=packets_path,
        output_path=report_path,
        findings_path=findings_path,
    )

    assert report["status"] == "ai_not_configured"
    assert report["packet_count"] == 2
    assert report["packet_product_ids"] == [15, 16]
    assert report["findings_written"] is False
    assert findings_path.exists() is False
    assert report["safety_flags"]["ai_api_called"] is False
    assert report["safety_flags"]["ocr_api_called"] is False
    assert report["safety_flags"]["api_key_or_cookie_read"] is False
    assert json.loads(report_path.read_text(encoding="utf-8"))["status"] == "ai_not_configured"


def test_can_write_empty_findings_when_explicitly_requested(tmp_path, monkeypatch):
    packets_path = tmp_path / "packets.json"
    findings_path = tmp_path / "findings.json"
    report_path = tmp_path / "analysis_report.json"
    _write_json(packets_path, {"packet_count": 0, "packet_product_ids": [], "packets": []})
    monkeypatch.delenv("SEMIAUTO_AI_FACT_PROVIDER", raising=False)
    monkeypatch.delenv("SEMIAUTO_AI_FACT_API_KEY", raising=False)

    report = run_semiauto_ai_fact_analysis(
        packets_path=packets_path,
        output_path=report_path,
        findings_path=findings_path,
        write_empty_findings=True,
    )

    assert report["status"] == "ai_not_configured"
    assert report["findings_written"] is True
    assert json.loads(findings_path.read_text(encoding="utf-8")) == {"findings": []}
    assert report["safety_flags"]["local_db_write_performed"] is False


def test_unsupported_configured_provider_stops_without_calling_ai(tmp_path, monkeypatch):
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "analysis_report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(packets_path, {"packet_count": 1, "packet_product_ids": [15], "packets": [{"product_id": 15}]})
    monkeypatch.setenv("SEMIAUTO_AI_FACT_PROVIDER", "openai")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_API_KEY", "test-key")

    report = run_semiauto_ai_fact_analysis(
        packets_path=packets_path,
        output_path=report_path,
        findings_path=findings_path,
    )

    assert report["status"] == "ai_provider_unsupported"
    assert report["provider"] == "openai"
    assert report["api_key_configured"] is True
    assert report["safety_flags"]["api_key_or_cookie_read"] is False
    assert report["safety_flags"]["ai_api_called"] is False
    assert findings_path.exists() is False


def test_openai_compatible_provider_writes_findings_with_fake_transport(tmp_path, monkeypatch):
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "analysis_report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(
        packets_path,
        {
            "packet_count": 2,
            "packet_product_ids": [15, 16],
            "packets": [
                {"product_id": 15, "evidence": {"page_html_excerpt": "重量(g) 2500 2个起批"}},
                {"product_id": 16, "evidence": {"page_html_excerpt": "ignored by --limit"}},
            ],
        },
    )
    monkeypatch.setenv("SEMIAUTO_AI_FACT_PROVIDER", "openai_compatible")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_MODEL", "glm-5.1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_API_KEY", "secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append({"url": url, "payload": payload, "headers": headers, "timeout_seconds": timeout_seconds})
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "findings": [
                                    {
                                        "product_id": 15,
                                        "field": "weight_g",
                                        "value": 2500,
                                        "unit": "g",
                                        "confidence": 0.9,
                                        "source_type": "page_html",
                                        "source_note": "页面包装信息显示 重量(g) 2500",
                                    }
                                ]
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ]
        }

    report = run_semiauto_ai_fact_analysis(
        packets_path=packets_path,
        output_path=report_path,
        findings_path=findings_path,
        limit=1,
        http_post=fake_post,
        timeout_seconds=7,
    )

    assert report["status"] == "analysis_completed"
    assert report["analysis_performed"] is True
    assert report["findings_written"] is True
    assert report["selected_product_ids"] == [15]
    assert report["safety_flags"]["ai_api_called"] is True
    assert report["safety_flags"]["ocr_api_called"] is False
    assert report["safety_flags"]["api_key_or_cookie_read"] is False
    assert calls[0]["url"] == "https://example.test/v1/chat/completions"
    assert calls[0]["payload"]["model"] == "glm-5.1"
    assert calls[0]["timeout_seconds"] == 7
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    assert findings["findings"][0]["value"] == 2500
    assert "secret-test-key" not in report_path.read_text(encoding="utf-8")


def test_openai_compatible_invalid_json_does_not_write_findings(tmp_path, monkeypatch):
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "analysis_report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(packets_path, {"packet_count": 1, "packet_product_ids": [15], "packets": [{"product_id": 15}]})
    monkeypatch.setenv("SEMIAUTO_AI_FACT_PROVIDER", "openai_compatible")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_MODEL", "glm-5.1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_API_KEY", "secret-test-key")

    def fake_post(url, payload, headers, timeout_seconds):
        return {"choices": [{"message": {"content": "not-json"}}]}

    report = run_semiauto_ai_fact_analysis(
        packets_path=packets_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
    )

    assert report["status"] == "ai_response_invalid"
    assert report["analysis_performed"] is False
    assert report["findings_written"] is False
    assert findings_path.exists() is False
    assert "secret-test-key" not in report_path.read_text(encoding="utf-8")


def test_openai_compatible_accepts_fenced_json_content(tmp_path, monkeypatch):
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "analysis_report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(packets_path, {"packet_count": 1, "packet_product_ids": [15], "packets": [{"product_id": 15}]})
    monkeypatch.setenv("SEMIAUTO_AI_FACT_PROVIDER", "openai_compatible")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_MODEL", "glm-5.1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_API_KEY", "secret-test-key")

    def fake_post(url, payload, headers, timeout_seconds):
        return {
            "choices": [
                {
                    "message": {
                        "content": (
                            "```json\n"
                            '{"findings":[{"product_id":15,"field":"weight_g","value":125,'
                            '"unit":"g","confidence":0.95,"source_type":"api_data",'
                            '"source_note":"specSnapshot.text: 重量(g)125"}]}\n'
                            "```"
                        )
                    }
                }
            ]
        }

    report = run_semiauto_ai_fact_analysis(
        packets_path=packets_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
    )

    assert report["status"] == "analysis_completed"
    assert report["findings_written"] is True
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    assert findings["findings"][0]["value"] == 125


def test_openai_compatible_records_packet_error_and_writes_successful_findings(tmp_path, monkeypatch):
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "analysis_report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(
        packets_path,
        {
            "packet_count": 2,
            "packet_product_ids": [15, 16],
            "packets": [{"product_id": 15}, {"product_id": 16}],
        },
    )
    monkeypatch.setenv("SEMIAUTO_AI_FACT_PROVIDER", "openai_compatible")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_MODEL", "glm-5.1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_API_KEY", "secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append(payload)
        if len(calls) == 1:
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "findings": [
                                        {
                                            "product_id": 15,
                                            "field": "weight_g",
                                            "value": 125,
                                            "unit": "g",
                                            "confidence": 0.95,
                                            "source_type": "api_data",
                                            "source_note": "specSnapshot.text: 重量(g)125",
                                        }
                                    ]
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            }
        return {"choices": [{"message": {"content": ""}}]}

    report = run_semiauto_ai_fact_analysis(
        packets_path=packets_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
    )

    assert report["status"] == "analysis_completed_with_packet_errors"
    assert report["analysis_performed"] is True
    assert report["findings_written"] is True
    assert report["packet_results"][0]["status"] == "completed"
    assert report["packet_results"][1]["status"] == "ai_response_invalid"
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    assert len(findings["findings"]) == 1


def test_openai_compatible_packet_runtime_error_is_recorded_after_success(tmp_path, monkeypatch):
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "analysis_report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(
        packets_path,
        {
            "packet_count": 2,
            "packet_product_ids": [15, 16],
            "packets": [{"product_id": 15}, {"product_id": 16}],
        },
    )
    monkeypatch.setenv("SEMIAUTO_AI_FACT_PROVIDER", "openai_compatible")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_MODEL", "glm-5.1")
    monkeypatch.setenv("SEMIAUTO_AI_FACT_API_KEY", "secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append(payload)
        if len(calls) == 1:
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "findings": [
                                        {
                                            "product_id": 15,
                                            "field": "weight_g",
                                            "value": 125,
                                            "unit": "g",
                                            "confidence": 0.95,
                                            "source_type": "api_data",
                                            "source_note": "specSnapshot.text: 重量(g)125",
                                        }
                                    ]
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            }
        raise RuntimeError("AI provider request failed: timed out")

    report = run_semiauto_ai_fact_analysis(
        packets_path=packets_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
    )

    assert report["status"] == "analysis_completed_with_packet_errors"
    assert report["packet_results"][1]["status"] == "ai_provider_error"
    assert report["findings_written"] is True
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    assert len(findings["findings"]) == 1
