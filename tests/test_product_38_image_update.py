from app.services.ozon_api import OzonAPIClient


PRODUCT_ID = 5178756010
PRODUCT_38_IMAGES = [
    "https://cxb17654785054-source.github.io/ozon-product-images/product-38/product_38_main.jpg",
    "https://cxb17654785054-source.github.io/ozon-product-images/product-38/product_38_extra_1.jpg",
    "https://cxb17654785054-source.github.io/ozon-product-images/product-38/product_38_extra_2.jpg",
    "https://cxb17654785054-source.github.io/ozon-product-images/product-38/product_38_extra_3.png",
]
FORBIDDEN_KEYS = {
    "items",
    "file_name",
    "sort",
    "primary_image",
    "offer_id",
    "stock",
    "stocks",
    "warehouse",
    "warehouse_id",
    "price",
    "attributes",
    "name",
    "description",
    "description_category_id",
    "type_id",
}


def _contains_key(value, key):
    if isinstance(value, dict):
        return key in value or any(_contains_key(child, key) for child in value.values())
    if isinstance(value, list):
        return any(_contains_key(child, key) for child in value)
    return False


async def test_product_38_picture_import_payload_matches_official_contract(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": True}

    monkeypatch.setattr(client, "_post", fake_post)

    await client.update_product_images(PRODUCT_ID, PRODUCT_38_IMAGES)

    assert calls == [
        (
            "v1/product/pictures/import",
            {
                "product_id": PRODUCT_ID,
                "images": PRODUCT_38_IMAGES,
            },
        )
    ]
    _, payload = calls[0]
    assert payload["product_id"] == PRODUCT_ID
    assert payload["images"] == PRODUCT_38_IMAGES
    assert all(isinstance(image, str) for image in payload["images"])
    assert payload["images"][0].endswith("product_38_main.jpg")
    for key in FORBIDDEN_KEYS:
        assert not _contains_key(payload, key), key
