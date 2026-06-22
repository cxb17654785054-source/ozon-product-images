import pytest

from app.services.ozon_api import OzonAPIClient
from tools import execute_product_38_min_stock_v2 as script


@pytest.mark.asyncio
async def test_update_stocks_v2_uses_new_endpoint_and_stocks_payload(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": [{"product_id": script.OZON_PRODUCT_ID, "errors": []}]}

    monkeypatch.setattr(client, "_post", fake_post)

    result = await client.update_stocks_v2(
        [
            {
                "offer_id": script.OFFER_ID,
                "product_id": script.OZON_PRODUCT_ID,
                "stock": script.TARGET_STOCK,
                "warehouse_id": 123456,
            }
        ]
    )

    assert result["result"][0]["errors"] == []
    assert calls == [
        (
            "v2/products/stocks",
            {
                "stocks": [
                    {
                        "offer_id": "PLATFORM-38",
                        "product_id": 5178756010,
                        "stock": 1,
                        "warehouse_id": 123456,
                    }
                ]
            },
        )
    ]


@pytest.mark.asyncio
async def test_product_38_min_stock_defaults_to_dry_run_without_api_call(monkeypatch):
    calls = []

    async def fake_update(self, stocks):
        calls.append(stocks)
        return {"unexpected": True}

    monkeypatch.setattr(script.OzonAPIClient, "update_stocks_v2", fake_update)

    result = await script.execute_product_38_min_stock_v2(warehouse_id=123456, execute=False)

    assert calls == []
    assert result["ozon_write_performed"] is False
    assert result["payload"] == {
        "stocks": [
            {
                "offer_id": "PLATFORM-38",
                "product_id": 5178756010,
                "stock": 1,
                "warehouse_id": 123456,
            }
        ]
    }
    assert result["plan"]["dry_run"] is True
    assert result["plan"]["would_call_ozon_stock_api"] is False


@pytest.mark.asyncio
async def test_product_38_min_stock_execute_calls_once_with_guarded_payload(monkeypatch):
    calls = []

    async def fake_update(self, stocks):
        calls.append(stocks)
        return {"result": [{"product_id": 5178756010, "errors": []}]}

    monkeypatch.setattr(script.OzonAPIClient, "update_stocks_v2", fake_update)

    result = await script.execute_product_38_min_stock_v2(warehouse_id=123456, execute=True)

    assert calls == [
        [
            {
                "offer_id": "PLATFORM-38",
                "product_id": 5178756010,
                "stock": 1,
                "warehouse_id": 123456,
            }
        ]
    ]
    assert result["ozon_write_performed"] is True
    assert result["safety"]["only_product_38"] is True
    assert result["safety"]["only_stock_1"] is True


def test_product_38_min_stock_rejects_missing_or_invalid_warehouse():
    with pytest.raises(ValueError, match="warehouse_id"):
        script.build_product_38_min_stock_payload(0)

    with pytest.raises(ValueError, match="warehouse_id"):
        script.validate_product_38_min_stock_payload(
            {
                "stocks": [
                    {
                        "offer_id": "PLATFORM-38",
                        "product_id": 5178756010,
                        "stock": 1,
                        "warehouse_id": "",
                    }
                ]
            }
        )


def test_product_38_min_stock_rejects_batch_or_wrong_product():
    with pytest.raises(ValueError, match="stocks.length"):
        script.validate_product_38_min_stock_payload({"stocks": []})

    with pytest.raises(ValueError, match="product_id"):
        script.validate_product_38_min_stock_payload(
            {
                "stocks": [
                    {
                        "offer_id": "PLATFORM-38",
                        "product_id": 39,
                        "stock": 1,
                        "warehouse_id": 123456,
                    }
                ]
            }
        )

    with pytest.raises(ValueError, match="stock"):
        script.validate_product_38_min_stock_payload(
            {
                "stocks": [
                    {
                        "offer_id": "PLATFORM-38",
                        "product_id": 5178756010,
                        "stock": 2,
                        "warehouse_id": 123456,
                    }
                ]
            }
        )
