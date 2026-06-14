# -*- coding: utf-8 -*-
"""Tests for the semiauto detail-image vision adapter."""
from __future__ import annotations

import json
from pathlib import Path

from tools.run_semiauto_detail_image_vision_analysis import run_semiauto_detail_image_vision_analysis


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _queue(image_url: str = "https://img.example/detail.jpg") -> dict:
    return {
        "queue_count": 1,
        "queue_product_ids": [17],
        "items": [
            {
                "product_id": 17,
                "name": "pet bowl",
                "missing_facts": ["length_cm", "width_cm", "height_cm"],
                "image_urls": [image_url],
            }
        ],
    }


def _packets() -> dict:
    return {
        "packet_count": 1,
        "packet_product_ids": [17],
        "packets": [{"product_id": 17, "negative_hints": {"capacity_terms_not_dimensions": ["400ml"]}}],
    }


def test_reports_not_configured_without_calling_or_writing_findings(tmp_path, monkeypatch):
    queue_path = tmp_path / "queue.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(queue_path, _queue())
    monkeypatch.delenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", raising=False)
    monkeypatch.delenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", raising=False)
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
    )

    assert report["status"] == "vision_not_configured"
    assert report["selected_product_ids"] == [17]
    assert report["findings_written"] is False
    assert findings_path.exists() is False
    assert report["safety_flags"]["ai_api_called"] is False
    assert report["safety_flags"]["api_key_or_cookie_read"] is False


def test_unsupported_provider_stops_without_calling_vision(tmp_path, monkeypatch):
    queue_path = tmp_path / "queue.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(queue_path, _queue())
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "openai")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "secret-test-key")

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
    )

    assert report["status"] == "vision_provider_unsupported"
    assert report["safety_flags"]["ai_api_called"] is False
    assert findings_path.exists() is False
    assert "secret-test-key" not in report_path.read_text(encoding="utf-8")


def test_minimax_vision_writes_source_bound_findings_and_runs_validator(tmp_path, monkeypatch):
    image_url = "https://img.example/detail.jpg"
    queue_path = tmp_path / "queue.json"
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    validation_path = tmp_path / "validation.json"
    repair_path = tmp_path / "repair.json"
    _write_json(queue_path, _queue(image_url))
    _write_json(packets_path, _packets())
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "minimax")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "secret-test-key")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_BASE_URL", "https://api.example/v1")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_MODEL", "MiniMax-M3")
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
                                        "product_id": 17,
                                        "field": "height_cm",
                                        "value": 24,
                                        "unit": "cm",
                                        "confidence": 0.92,
                                        "source_type": "detail_image_ocr",
                                        "source_note": "detail image shows vertical arrow labeled 24CM",
                                        "source_image": image_url,
                                    }
                                ]
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ]
        }

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
        packets_path=packets_path,
        validation_output_path=validation_path,
        repair_input_output_path=repair_path,
        http_post=fake_post,
        timeout_seconds=9,
    )

    assert report["status"] == "vision_analysis_completed"
    assert report["analysis_performed"] is True
    assert report["findings_written"] is True
    assert report["validator_status"] == "accepted_with_repair_draft"
    assert report["validator_accepted_count"] == 1
    assert calls[0]["url"] == "https://api.example/v1/chat/completions"
    assert calls[0]["payload"]["model"] == "MiniMax-M3"
    assert calls[0]["payload"]["messages"][1]["content"][1]["image_url"]["url"] == image_url
    assert calls[0]["timeout_seconds"] == 9
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    assert findings["findings"][0]["source_image"] == image_url
    assert json.loads(validation_path.read_text(encoding="utf-8"))["accepted_count"] == 1
    assert "secret-test-key" not in report_path.read_text(encoding="utf-8")


def test_minimax_default_base_url_uses_current_api_domain(tmp_path, monkeypatch):
    image_url = "https://img.example/detail.jpg"
    queue_path = tmp_path / "queue.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(queue_path, _queue(image_url))
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "minimax")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "secret-test-key")
    monkeypatch.delenv("SEMIAUTO_DETAIL_IMAGE_VISION_BASE_URL", raising=False)
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append({"url": url, "headers": headers})
        return {"choices": [{"message": {"content": json.dumps({"findings": []})}}]}

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
        run_validation=False,
    )

    assert report["status"] == "vision_analysis_completed"
    assert calls[0]["url"] == "https://api.minimaxi.com/v1/chat/completions"
    assert calls[0]["headers"]["Authorization"] == "Bearer secret-test-key"


def test_minimax_can_use_global_api_key_without_dedicated_vision_env(tmp_path, monkeypatch):
    image_url = "https://img.example/detail.jpg"
    queue_path = tmp_path / "queue.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(queue_path, _queue(image_url))
    monkeypatch.delenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", raising=False)
    monkeypatch.delenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", raising=False)
    monkeypatch.setenv("MINIMAX_API_KEY", "global-secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append({"url": url, "headers": headers})
        return {"choices": [{"message": {"content": json.dumps({"findings": []})}}]}

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
        run_validation=False,
    )

    assert report["status"] == "vision_analysis_completed"
    assert report["provider"] == "minimax"
    assert report["api_key_configured"] is True
    assert calls[0]["headers"]["Authorization"] == "Bearer global-secret-test-key"
    assert "global-secret-test-key" not in report_path.read_text(encoding="utf-8")


def test_minimax_auth_failure_falls_back_to_global_api_key(tmp_path, monkeypatch):
    image_url = "https://img.example/detail.jpg"
    queue_path = tmp_path / "queue.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(queue_path, _queue(image_url))
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "minimax")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "stale-vision-key")
    monkeypatch.setenv("MINIMAX_API_KEY", "global-secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append(headers["Authorization"])
        if headers["Authorization"] == "Bearer stale-vision-key":
            raise RuntimeError(
                "vision provider HTTP 401: "
                "{\"error\":{\"type\":\"authorized_error\",\"message\":\"login fail: "
                "Please carry the API secret key in the 'Authorization' field\"}}"
            )
        return {"choices": [{"message": {"content": json.dumps({"findings": []})}}]}

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
        run_validation=False,
    )

    assert report["status"] == "vision_analysis_completed"
    assert report["api_key_env_used"] == "MINIMAX_API_KEY"
    assert report["api_key_fallback_attempted"] is True
    assert report["auth_failed_api_key_envs"] == ["SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY"]
    assert calls == ["Bearer stale-vision-key", "Bearer global-secret-test-key"]
    report_text = report_path.read_text(encoding="utf-8")
    assert "stale-vision-key" not in report_text
    assert "global-secret-test-key" not in report_text


def test_minimax_text_model_is_rejected_before_image_call(tmp_path, monkeypatch):
    queue_path = tmp_path / "queue.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    _write_json(queue_path, _queue())
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "minimax")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "secret-test-key")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_MODEL", "MiniMax-M2.7-highspeed")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append(payload)
        return {"choices": [{"message": {"content": json.dumps({"findings": []})}}]}

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
    )

    assert report["status"] == "vision_model_unsupported_for_images"
    assert calls == []
    assert findings_path.exists() is False
    assert "secret-test-key" not in report_path.read_text(encoding="utf-8")


def test_response_with_wrong_source_image_is_filtered_before_validator(tmp_path, monkeypatch):
    image_url = "https://img.example/detail.jpg"
    queue_path = tmp_path / "queue.json"
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    validation_path = tmp_path / "validation.json"
    repair_path = tmp_path / "repair.json"
    _write_json(queue_path, _queue(image_url))
    _write_json(packets_path, _packets())
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "minimax")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "secret-test-key")

    def fake_post(url, payload, headers, timeout_seconds):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "findings": [
                                    {
                                        "product_id": 17,
                                        "field": "height_cm",
                                        "value": 24,
                                        "unit": "cm",
                                        "confidence": 0.92,
                                        "source_type": "detail_image_ocr",
                                        "source_note": "wrong image source",
                                        "source_image": "https://img.example/other.jpg",
                                    }
                                ]
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ]
        }

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
        packets_path=packets_path,
        validation_output_path=validation_path,
        repair_input_output_path=repair_path,
        http_post=fake_post,
    )

    assert report["status"] == "vision_analysis_completed"
    assert report["image_results"][0]["raw_finding_count"] == 1
    assert report["image_results"][0]["accepted_for_validator_count"] == 0
    assert report["validator_status"] == "rejected"
    assert json.loads(findings_path.read_text(encoding="utf-8"))["findings"] == []


def test_provider_error_on_one_image_is_recorded_after_success(tmp_path, monkeypatch):
    queue_path = tmp_path / "queue.json"
    packets_path = tmp_path / "packets.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    validation_path = tmp_path / "validation.json"
    repair_path = tmp_path / "repair.json"
    first_image = "https://img.example/one.jpg"
    second_image = "https://img.example/two.jpg"
    queue = _queue(first_image)
    queue["items"][0]["image_urls"] = [first_image, second_image]
    _write_json(queue_path, queue)
    _write_json(packets_path, _packets())
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "minimax")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append(payload)
        source_image = payload["messages"][1]["content"][1]["image_url"]["url"]
        if source_image == second_image:
            raise RuntimeError("vision provider request failed: timed out")
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "findings": [
                                    {
                                        "product_id": 17,
                                        "field": "height_cm",
                                        "value": 24,
                                        "unit": "cm",
                                        "confidence": 0.92,
                                        "source_type": "detail_image_ocr",
                                        "source_note": "detail image shows vertical arrow labeled 24CM",
                                        "source_image": first_image,
                                    }
                                ]
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ]
        }

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
        packets_path=packets_path,
        validation_output_path=validation_path,
        repair_input_output_path=repair_path,
        http_post=fake_post,
    )

    assert report["status"] == "vision_analysis_completed_with_image_errors"
    assert len(calls) == 2
    assert report["image_results"][0]["status"] == "completed"
    assert report["image_results"][1]["status"] == "vision_provider_error"
    assert report["findings_written"] is True
    assert json.loads(validation_path.read_text(encoding="utf-8"))["accepted_count"] == 1


def test_can_filter_queue_by_product_id_before_calling_provider(tmp_path, monkeypatch):
    queue_path = tmp_path / "queue.json"
    report_path = tmp_path / "report.json"
    findings_path = tmp_path / "findings.json"
    queue = _queue("https://img.example/first.jpg")
    queue["queue_count"] = 2
    queue["queue_product_ids"] = [17, 39]
    queue["items"].append(
        {
            "product_id": 39,
            "name": "pet backpack",
            "missing_facts": ["length_cm", "width_cm", "height_cm"],
            "image_urls": ["https://img.example/backpack.jpg"],
        }
    )
    _write_json(queue_path, queue)
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "minimax")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append(payload["messages"][1]["content"][1]["image_url"]["url"])
        return {"choices": [{"message": {"content": json.dumps({"findings": []})}}]}

    report = run_semiauto_detail_image_vision_analysis(
        queue_path=queue_path,
        output_path=report_path,
        findings_path=findings_path,
        http_post=fake_post,
        run_validation=False,
        product_ids={39},
    )

    assert report["selected_product_ids"] == [39]
    assert calls == ["https://img.example/backpack.jpg"]
