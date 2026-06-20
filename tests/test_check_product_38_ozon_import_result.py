import json

import pytest

from tools import check_product_38_ozon_import_result as script


@pytest.mark.asyncio
async def test_check_import_result_calls_only_import_info_endpoint(monkeypatch):
    calls = []

    async def fake_post(self, endpoint, payload, retries=2, timeout=30.0):
        calls.append((endpoint, payload, retries))
        return {
            "result": {
                "items": [
                    {
                        "offer_id": "PLATFORM-38",
                        "product_id": 123456789,
                        "status": "imported",
                        "errors": [],
                    }
                ]
            }
        }

    monkeypatch.setattr(script.OzonAPIClient, "_post", fake_post)

    result = await script.check_import_result()

    assert calls == [
        (
            "v1/product/import/info",
            {"task_id": 4879450823},
            1,
        )
    ]
    assert result["success"] is True
    assert result["offer_id"] == "PLATFORM-38"
    assert result["ozon_product_id"] == 123456789
    assert result["safety"]["product_import_performed"] is False
    assert result["safety"]["stock_update_performed"] is False


def test_main_writes_structured_result(monkeypatch, tmp_path):
    output_path = tmp_path / "product_38_ozon_import_result.json"
    monkeypatch.setattr(script, "OUTPUT_PATH", output_path)

    async def fake_check_import_result():
        return {
            "task_id": 4879450823,
            "endpoint": "v1/product/import/info",
            "rate_limited": False,
            "success": False,
            "pending": True,
        }

    monkeypatch.setattr(script, "check_import_result", fake_check_import_result)

    assert script.main() == 0
    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert data["task_id"] == 4879450823
    assert data["endpoint"] == "v1/product/import/info"


def test_warning_level_item_errors_do_not_make_import_failed():
    result = script.summarize_import_result(
        {
            "status": "imported",
            "result": {
                "items": [
                    {
                        "offer_id": "PLATFORM-38",
                        "product_id": 5178756010,
                        "status": "imported",
                        "errors": [
                            {
                                "code": "primary_image_load_failed",
                                "level": "warning",
                                "message": "image load failed",
                            }
                        ],
                    }
                ]
            },
        }
    )

    assert result["success"] is True
    assert result["failed"] is False
    assert result["item_errors"] == []
    assert result["item_warnings"] == [
        {
            "code": "primary_image_load_failed",
            "level": "warning",
            "message": "image load failed",
        }
    ]
