# -*- coding: utf-8 -*-
"""Tests for Ozon category metadata cache router endpoints."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.ozon_category_metadata import OzonCategoryMetadataCache


class FakeOzonMetadataClient:
    """Fake client for testing without real Ozon API calls."""

    def __init__(self):
        self.tree_calls = 0
        self.attribute_calls = 0

    async def get_category_tree(self):
        self.tree_calls += 1
        return {
            "result": [
                {
                    "description_category_id": 123456,
                    "category_name": "Товары для животных",
                    "children": [],
                }
            ]
        }

    async def get_category_attributes(
        self, description_category_id: int, type_id: int, language: str = "RU"
    ):
        self.attribute_calls += 1
        return {
            "result": [
                {"id": 85, "name": "Бренд", "is_required": True, "dictionary_id": 9710},
            ]
        }

    async def get_category_attribute_values(
        self,
        description_category_id: int,
        type_id: int,
        attribute_id: int,
        language: str = "RU",
        last_value_id: int = 0,
        limit: int = 5000,
    ):
        return {"result": [], "has_next": False}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def cache_with_tree(tmp_path, monkeypatch):
    """Create a cache instance with pre-populated category tree."""
    tree_data = {
        "categories": [
            {"description_category_id": 123456, "category_name": "Товары для животных"}
        ],
        "source": "ozon_seller_api",
        "cached_at": "2026-05-29T00:00:00Z",
    }
    (tmp_path / "category_tree.json").write_text(
        json.dumps(tree_data, ensure_ascii=False), encoding="utf-8"
    )

    fake_client = FakeOzonMetadataClient()
    cache = OzonCategoryMetadataCache(cache_dir=tmp_path, client=fake_client)

    monkeypatch.setattr(
        "app.routers.ozon_api.get_metadata_cache", lambda: cache
    )
    return cache


@pytest.fixture
def cache_with_metadata(tmp_path, monkeypatch):
    """Create a cache instance with pre-populated category metadata."""
    metadata = {
        "description_category_id": 123456,
        "type_id": 98765,
        "language": "RU",
        "required_attribute_ids": [85],
        "optional_attribute_ids": [],
        "dictionary_attribute_ids": [],
        "dictionary_values": {},
        "attributes": [{"id": 85, "name": "Бренд", "is_required": True}],
        "source": "ozon_seller_api",
        "cached_at": "2026-05-29T00:00:00Z",
    }
    (tmp_path / "category_123456_type_98765.json").write_text(
        json.dumps(metadata, ensure_ascii=False), encoding="utf-8"
    )

    fake_client = FakeOzonMetadataClient()
    cache = OzonCategoryMetadataCache(cache_dir=tmp_path, client=fake_client)

    monkeypatch.setattr(
        "app.routers.ozon_api.get_metadata_cache", lambda: cache
    )
    return cache


@pytest.fixture
def empty_cache(tmp_path, monkeypatch):
    """Create an empty cache instance."""
    fake_client = FakeOzonMetadataClient()
    cache = OzonCategoryMetadataCache(cache_dir=tmp_path, client=fake_client)

    monkeypatch.setattr(
        "app.routers.ozon_api.get_metadata_cache", lambda: cache
    )
    return cache


# ─── Category Tree Cache Tests ─────────────────────────────────────


def test_get_category_tree_cache_returns_cached_data(client, cache_with_tree):
    """GET /category-tree/cache returns cached tree if present."""
    resp = client.get("/api/ozon/category-tree/cache")

    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "ozon_seller_api"
    assert data["categories"][0]["description_category_id"] == 123456


def test_get_category_tree_cache_returns_404_when_missing(client, empty_cache):
    """GET /category-tree/cache returns 404 with clear detail when cache missing."""
    resp = client.get("/api/ozon/category-tree/cache")

    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_refresh_category_tree_cache_refreshes_and_returns(client, empty_cache):
    """POST /category-tree/cache/refresh refreshes and returns tree metadata."""
    resp = client.post("/api/ozon/category-tree/cache/refresh")

    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "ozon_seller_api"
    assert data["categories"][0]["description_category_id"] == 123456
    assert empty_cache.client.tree_calls == 1


# ─── Category Metadata Cache Tests ───────────────────────────────────


def test_get_category_metadata_cache_returns_cached_data(client, cache_with_metadata):
    """GET /category-metadata/cache returns cached metadata if present."""
    resp = client.get(
        "/api/ozon/category-metadata/cache",
        params={"description_category_id": 123456, "type_id": 98765},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["description_category_id"] == 123456
    assert data["type_id"] == 98765
    assert data["required_attribute_ids"] == [85]


def test_get_category_metadata_cache_returns_404_when_missing(client, empty_cache):
    """GET /category-metadata/cache returns 404 with clear detail when missing."""
    resp = client.get(
        "/api/ozon/category-metadata/cache",
        params={"description_category_id": 123456, "type_id": 98765},
    )

    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_refresh_category_metadata_cache_refreshes_and_returns(client, empty_cache):
    """POST /category-metadata/cache/refresh refreshes and returns metadata."""
    resp = client.post(
        "/api/ozon/category-metadata/cache/refresh",
        json={"description_category_id": 123456, "type_id": 98765, "language": "RU"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["description_category_id"] == 123456
    assert data["type_id"] == 98765
    assert data["required_attribute_ids"] == [85]
    assert empty_cache.client.attribute_calls == 1


def test_refresh_category_metadata_cache_uses_default_language(client, empty_cache):
    """POST /category-metadata/cache/refresh uses RU as default language."""
    resp = client.post(
        "/api/ozon/category-metadata/cache/refresh",
        json={"description_category_id": 123456, "type_id": 98765},
    )

    assert resp.status_code == 200
    assert empty_cache.client.attribute_calls == 1
