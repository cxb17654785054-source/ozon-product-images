import json

import pytest

from tools import check_product_38_ozon_created_card as script


@pytest.mark.asyncio
async def test_check_created_card_calls_only_product_info_list_endpoint(monkeypatch):
    calls = []

    async def fake_post(self, endpoint, payload, retries=2, timeout=30.0):
        calls.append((endpoint, payload, retries))
        return {
            "items": [
                {
                    "id": 5178756010,
                    "offer_id": "PLATFORM-38",
                    "name": "Product 38",
                    "status": "imported",
                    "visibility": "VISIBLE",
                    "errors": [],
                }
            ]
        }

    monkeypatch.setattr(script.OzonAPIClient, "_post", fake_post)

    result = await script.check_created_card()

    assert calls == [("v3/product/info/list", {"product_id": [5178756010]}, 1)]
    assert result["card_exists"] is True
    assert result["offer_id"] == "PLATFORM-38"
    assert result["ozon_product_id"] == 5178756010
    assert result["safety"]["product_import_performed"] is False
    assert result["safety"]["stock_endpoint_called"] is False
    assert result["safety"]["stock_quantity_set"] == 0


def test_summarize_created_card_extracts_image_warnings():
    result = script.summarize_created_card(
        {
            "result": {
                "items": [
                    {
                        "product_id": 5178756010,
                        "offer_id": "PLATFORM-38",
                        "statuses": {"state": "moderation", "status_moderate": "ON_MODERATION"},
                        "errors": [
                            {
                                "code": "primary_image_load_failed",
                                "level": "ERROR_LEVEL_WARNING",
                                "message": "image load failed",
                            },
                        ],
                        "validation_warnings": [
                            {"code": "other_warning", "message": "category condition"},
                        ],
                    }
                ]
            }
        }
    )

    assert result["card_exists"] is True
    assert result["status"] == "moderation"
    assert result["moderation_status"] == "ON_MODERATION"
    assert result["validation_errors"] == []
    assert result["validation_warnings"] == [
        {"code": "other_warning", "message": "category condition"},
        {
            "code": "primary_image_load_failed",
            "level": "ERROR_LEVEL_WARNING",
            "message": "image load failed",
        },
    ]
    assert result["image_warnings"] == [
        {
            "code": "primary_image_load_failed",
            "level": "ERROR_LEVEL_WARNING",
            "message": "image load failed",
        }
    ]


def test_main_writes_structured_result(monkeypatch, tmp_path):
    output_path = tmp_path / "product_38_ozon_created_card_verification.json"
    monkeypatch.setattr(script, "OUTPUT_PATH", output_path)

    async def fake_check_created_card():
        return {
            "endpoint": "v3/product/info/list",
            "rate_limited": False,
            "card_exists": True,
        }

    monkeypatch.setattr(script, "check_created_card", fake_check_created_card)

    assert script.main() == 0
    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert data["endpoint"] == "v3/product/info/list"
    assert data["card_exists"] is True
