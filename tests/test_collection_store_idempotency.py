# -*- coding: utf-8 -*-
"""Tests for browser-extension collection sync idempotency."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import BackgroundTasks
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.collected_product import CollectedProduct
from app.routers.collection import (
    ImageEvidenceRequest,
    StoreProductRequest,
    build_product_image_evidence,
    get_product_image_evidence,
    list_products,
    store_product,
)


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def _session_factory(db_url: str):
    engine = create_async_engine(db_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


def _request(**overrides) -> StoreProductRequest:
    data = {
        "name": "真实采集宠物喂食玩具",
        "category": "宠物用品",
        "keyword_ru": "игрушка кормушка для кошек",
        "price_cny": 9.9,
        "weight_g": 120,
        "length_cm": 8,
        "width_cm": 7,
        "height_cm": 6,
        "supplier": "真实1688供应商",
        "url_1688": "https://detail.1688.com/offer/990001.html",
        "main_image": "https://cbu01.alicdn.com/img/example.jpg",
        "images": ["https://cbu01.alicdn.com/img/example.jpg"],
        "sku_options": ["绿色"],
        "sku_prices": [9.9],
    }
    data.update(overrides)
    return StoreProductRequest(**data)


async def test_store_product_replays_by_url_without_duplicate_rows(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    try:
        async with session_factory() as session:
            first = await store_product(_request(), BackgroundTasks(), session)
            second = await store_product(
                _request(name="更新后的真实采集宠物喂食玩具", price_cny=11.5),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert first["success"] is True
        assert first["idempotent_replay"] is False
        assert second["success"] is True
        assert second["idempotent_replay"] is True
        assert second["product_id"] == first["product_id"]
        assert len(rows) == 1
        assert rows[0].name == "更新后的真实采集宠物喂食玩具"
        assert rows[0].price_cny == 11.5
        assert rows[0].url_1688 == "https://detail.1688.com/offer/990001.html"
    finally:
        await engine.dispose()


async def test_store_product_replay_refreshes_updated_at(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    try:
        async with session_factory() as session:
            first = await store_product(_request(), BackgroundTasks(), session)

            row = (await session.execute(select(CollectedProduct))).scalars().one()
            old_updated_at = _utcnow_naive() - timedelta(days=1)
            row.updated_at = old_updated_at
            await session.commit()

            second = await store_product(
                _request(name="重放刷新更新时间"),
                BackgroundTasks(),
                session,
            )
            refreshed = (await session.execute(select(CollectedProduct))).scalars().one()

        assert first["success"] is True
        assert second["success"] is True
        assert second["idempotent_replay"] is True
        assert refreshed.updated_at is not None
        assert refreshed.updated_at > old_updated_at
    finally:
        await engine.dispose()


async def test_image_evidence_route_builds_manifest_without_ai_or_network(tmp_path, monkeypatch):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    monkeypatch.chdir(tmp_path)
    try:
        async with session_factory() as session:
            product = CollectedProduct(
                name="detail image product",
                all_images='[{"url":"https://cbu01.alicdn.com/img/detail.jpg","source_role":"detail_image"}]',
            )
            session.add(product)
            await session.commit()
            await session.refresh(product)

            result = await build_product_image_evidence(
                product.id,
                ImageEvidenceRequest(download=False, max_ai_images=8, run_ai=False),
                session,
            )

        assert result["success"] is True
        assert result["run_ai"] is False
        assert result["counts"]["detail"] == 1
        assert len(result["selected_ai_images"]) == 1
        assert Path(result["manifest_path"]).exists()
    finally:
        await engine.dispose()


async def test_image_evidence_route_reads_existing_manifest_without_rebuilding(tmp_path, monkeypatch):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    monkeypatch.chdir(tmp_path)
    try:
        async with session_factory() as session:
            product = CollectedProduct(name="detail image product")
            session.add(product)
            await session.commit()
            await session.refresh(product)

            manifest_path = tmp_path / "data" / "collection_images" / str(product.id) / "manifest.json"
            manifest_path.parent.mkdir(parents=True)
            manifest_path.write_text(
                json.dumps(
                    {
                        "product_id": product.id,
                        "manifest_path": str(manifest_path),
                        "counts": {"total": 3, "detail": 2},
                        "selected_ai_images": [
                            {
                                "url": "https://cbu01.alicdn.com/img/detail.jpg",
                                "role": "detail",
                                "source_field": "api_data.detailEvidencePacket.detail_image_urls",
                            }
                        ],
                        "items": [
                            {
                                "url": "https://cbu01.alicdn.com/img/detail.jpg",
                                "role": "detail",
                                "source_field": "api_data.detailEvidencePacket.detail_image_urls",
                                "download_status": "downloaded",
                                "local_path": "data/collection_images/1/detail/detail.jpg",
                            },
                            {
                                "url": "https://cbu01.alicdn.com/img/detail-2.jpg",
                                "role": "detail",
                                "source_field": "api_data.detailEvidencePacket.detail_image_urls",
                                "download_status": "downloaded",
                                "local_path": "data/collection_images/1/detail/detail-2.jpg",
                            },
                        ],
                        "blocker": "",
                    }
                ),
                encoding="utf-8",
            )

            result = await get_product_image_evidence(product.id, session)

        assert result["success"] is True
        assert result["counts"]["detail"] == 2
        assert result["selected_ai_images"][0]["source_field"] == "api_data.detailEvidencePacket.detail_image_urls"
        assert [item["url"] for item in result["manual_detail_candidates"]] == [
            "https://cbu01.alicdn.com/img/detail.jpg",
            "https://cbu01.alicdn.com/img/detail-2.jpg",
        ]
        assert result["message"] == "existing image evidence manifest loaded"
    finally:
        await engine.dispose()


async def test_list_products_orders_replayed_products_by_updated_at(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    try:
        async with session_factory() as session:
            first = await store_product(
                _request(
                    name="older offer refreshed later",
                    url_1688="https://detail.1688.com/offer/990001.html",
                ),
                BackgroundTasks(),
                session,
            )
            second = await store_product(
                _request(
                    name="newer offer by collected time",
                    url_1688="https://detail.1688.com/offer/990002.html",
                ),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()
            old_updated_at = _utcnow_naive() - timedelta(days=1)
            for row in rows:
                row.updated_at = old_updated_at
            await session.commit()

            replayed = await store_product(
                _request(
                    name="older offer refreshed later",
                    url_1688="https://detail.1688.com/offer/990001.html",
                    price_cny=12.8,
                ),
                BackgroundTasks(),
                session,
            )
            listed = await list_products(session, limit=10, offset=0, status=None)

        assert first["success"] is True
        assert second["success"] is True
        assert replayed["success"] is True
        assert replayed["idempotent_replay"] is True
        assert listed["products"][0]["id"] == first["product_id"]
        assert listed["products"][0]["name"] == "older offer refreshed later"
        assert listed["products"][0]["updated_at"]
    finally:
        await engine.dispose()


async def test_store_product_replays_by_offer_id_when_url_shape_changes(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    try:
        async with session_factory() as session:
            first = await store_product(
                _request(url_1688="https://detail.1688.com/offer/990001.html?spm=a261y.7663282"),
                BackgroundTasks(),
                session,
            )
            second = await store_product(
                _request(
                    name="短链接重放后的商品",
                    price_cny=12.3,
                    url_1688="https://detail.1688.com/offer/990001.html",
                ),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert first["success"] is True
        assert first["idempotent_replay"] is False
        assert second["success"] is True
        assert second["idempotent_replay"] is True
        assert second["product_id"] == first["product_id"]
        assert len(rows) == 1
        assert rows[0].name == "短链接重放后的商品"
        assert rows[0].price_cny == 12.3
        assert rows[0].url_1688 == "https://detail.1688.com/offer/990001.html"
    finally:
        await engine.dispose()


async def test_store_product_replay_does_not_overwrite_stronger_facts_with_defaults(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    try:
        async with session_factory() as session:
            first = await store_product(
                _request(
                    weight_g=790,
                    length_cm=36.5,
                    width_cm=26.5,
                    height_cm=31.0,
                    main_image="https://cbu01.alicdn.com/img/strong.jpg",
                    description="详情页提取到的真实尺寸重量",
                ),
                BackgroundTasks(),
                session,
            )
            second = await store_product(
                _request(
                    name="插件重放但事实缺失",
                    weight_g=500,
                    length_cm=0,
                    width_cm=0,
                    height_cm=0,
                    main_image="",
                    description="",
                ),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert first["success"] is True
        assert second["success"] is True
        assert second["idempotent_replay"] is True
        assert len(rows) == 1
        assert rows[0].name == "插件重放但事实缺失"
        assert rows[0].weight_g == 790
        assert rows[0].length_cm == 36.5
        assert rows[0].width_cm == 26.5
        assert rows[0].height_cm == 31.0
        assert rows[0].main_image == "https://cbu01.alicdn.com/img/strong.jpg"
        assert rows[0].description == "详情页提取到的真实尺寸重量"
    finally:
        await engine.dispose()


async def test_store_product_missing_weight_stores_zero_not_default_500(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    try:
        async with session_factory() as session:
            result = await store_product(
                _request(weight_g=0, sku_weights=[], api_data="", page_html=""),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert result["success"] is True
        assert len(rows) == 1
        assert rows[0].weight_g == 0
    finally:
        await engine.dispose()


async def test_store_product_rejects_risky_packaging_weight_from_plugin_payload(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    api_data = {
        "contextFacts": {
            "productPackInfo": {"fields": {"unitWeight": "2.500"}},
        },
        "specSnapshot": {
            "text": "包装信息 商品件重尺 重量(g) 2500",
        },
    }
    try:
        async with session_factory() as session:
            result = await store_product(
                _request(
                    weight_g=2500,
                    sku_weights=[2500],
                    api_data=api_data,
                    page_html="包装信息 商品件重尺 重量(g) 2500 商品详情",
                ),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert result["success"] is True
        assert len(rows) == 1
        assert rows[0].weight_g == 0
        assert json.loads(rows[0].sku_weights) == []
        stored_api_data = json.loads(rows[0].api_data)
        assert "rejected_risky_packaging_or_piece_weight_as_product_weight" in stored_api_data["collectionSafetyNotes"]
        assert "rejected_risky_packaging_or_piece_weight_as_sku_weight" in stored_api_data["collectionSafetyNotes"]
    finally:
        await engine.dispose()


async def test_store_product_missing_min_order_stores_zero_not_default_one(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    try:
        async with session_factory() as session:
            result = await store_product(
                _request(min_order=0, page_html="", api_data=""),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert result["success"] is True
        assert len(rows) == 1
        assert rows[0].min_order == 0
    finally:
        await engine.dispose()


async def test_store_product_replay_does_not_overwrite_strong_min_order_with_unknown(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    try:
        async with session_factory() as session:
            first = await store_product(
                _request(min_order=2, page_html="<span>2个起批</span>"),
                BackgroundTasks(),
                session,
            )
            second = await store_product(
                _request(name="插件重放但起订缺失", min_order=0, page_html=""),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert first["success"] is True
        assert second["success"] is True
        assert second["idempotent_replay"] is True
        assert len(rows) == 1
        assert rows[0].min_order == 2
    finally:
        await engine.dispose()


async def test_store_product_replay_replaces_legacy_all_images_with_role_aware_capture(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    legacy_images = json.dumps(
        [
            "https://cbu01.alicdn.com/img/main.jpg",
            "https://cbu01.alicdn.com/img/gallery.jpg",
        ],
        ensure_ascii=False,
    )
    role_aware_images = json.dumps(
        [
            {
                "url": "https://cbu01.alicdn.com/img/detail-long.jpg",
                "source_role": "detail_image",
                "selection_reason": "detail_container_html_url",
                "natural_width": 750,
                "natural_height": 2200,
            },
            {
                "url": "https://cbu01.alicdn.com/img/selling.jpg",
                "source_role": "selling_point_image",
                "selection_reason": "feature_context",
                "natural_width": 750,
                "natural_height": 900,
            },
        ],
        ensure_ascii=False,
    )
    try:
        async with session_factory() as session:
            first = await store_product(
                _request(all_images=legacy_images),
                BackgroundTasks(),
                session,
            )
            second = await store_product(
                _request(name="新版插件重放图片角色", all_images=role_aware_images),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert first["success"] is True
        assert second["success"] is True
        assert second["idempotent_replay"] is True
        assert len(rows) == 1
        stored_images = json.loads(rows[0].all_images)
        assert stored_images[0]["source_role"] == "detail_image"
        assert stored_images[1]["source_role"] == "selling_point_image"
    finally:
        await engine.dispose()


async def test_store_product_replay_does_not_overwrite_role_aware_all_images_with_empty_payload(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    role_aware_images = json.dumps(
        [
            {
                "url": "https://cbu01.alicdn.com/img/detail-long.jpg",
                "source_role": "detail_image",
                "selection_reason": "detail_container_html_url",
            },
        ],
        ensure_ascii=False,
    )
    try:
        async with session_factory() as session:
            first = await store_product(
                _request(all_images=role_aware_images),
                BackgroundTasks(),
                session,
            )
            second = await store_product(
                _request(name="旧插件空图重放", all_images="[]"),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert first["success"] is True
        assert second["success"] is True
        assert second["idempotent_replay"] is True
        assert len(rows) == 1
        stored_images = json.loads(rows[0].all_images)
        assert stored_images[0]["source_role"] == "detail_image"
    finally:
        await engine.dispose()


async def test_store_product_replay_replaces_unclassified_all_images_with_detail_capture(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    unclassified_images = json.dumps(
        [{"url": "https://cbu01.alicdn.com/img/old.jpg"}],
        ensure_ascii=False,
    )
    detail_images = json.dumps(
        [
            {
                "url": "https://cbu01.alicdn.com/img/detail.jpg",
                "source_role": "detail_image",
                "selection_reason": "ratio_detail",
            },
        ],
        ensure_ascii=False,
    )
    try:
        async with session_factory() as session:
            first = await store_product(
                _request(all_images=unclassified_images),
                BackgroundTasks(),
                session,
            )
            second = await store_product(
                _request(name="新版插件详情图重放", all_images=detail_images),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert first["success"] is True
        assert second["success"] is True
        assert second["idempotent_replay"] is True
        assert len(rows) == 1
        stored_images = json.loads(rows[0].all_images)
        assert stored_images[0]["source_role"] == "detail_image"
        assert stored_images[0]["url"].endswith("/detail.jpg")
    finally:
        await engine.dispose()


async def test_store_product_accepts_object_array_images_and_api_data_summary(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    all_images = [
        {
            "url": "https://cbu01.alicdn.com/img/detail-object.jpg",
            "source_role": "detail_image",
            "image_role_reason": "detail_container_html_url",
        }
    ]
    api_data = {
        "imageCaptureSummary": {
            "total": 1,
            "byRole": {"detail_image": 1},
            "samples": all_images,
        },
        "specSnapshot": {"text": "重量(g)120"},
    }
    try:
        async with session_factory() as session:
            result = await store_product(
                _request(all_images=all_images, api_data=api_data),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert result["success"] is True
        assert len(rows) == 1
        stored_images = json.loads(rows[0].all_images)
        stored_api_data = json.loads(rows[0].api_data)
        assert stored_images[0]["source_role"] == "detail_image"
        assert stored_api_data["imageCaptureSummary"]["byRole"]["detail_image"] == 1
    finally:
        await engine.dispose()


async def test_store_product_sanitizes_page_chrome_images_before_persisting(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'ozon.db'}"
    engine, session_factory = await _session_factory(db_url)
    all_images = [
        {
            "url": "https://dmtracking.1688.com/b.jpg",
            "source_role": "unknown_image",
        },
        {
            "url": "https://cbu01.alicdn.com/cms/upload/2015/839/305/2503938_1964054271.png",
            "source_role": "unknown_image",
        },
        {
            "url": "https://gw.alicdn.com/imgextra/i4/O1CN01PSCyn71m4hnAGoMEY_!!6000000004901-2-tps-1428-226.png",
            "source_role": "unknown_image",
        },
        {
            "url": "https://img.alicdn.com/imgextra/i1/6000000005499/O1CN01VqdNZ81qUb6eTeQAE_!!6000000005499-0-tbvideo.jpg",
            "source_role": "unknown_image",
        },
        {
            "url": "https://cbu01.alicdn.com/img/ibank/O1CN01real_!!2222387482083-0-cib.jpg_sum.jpg",
            "source_role": "detail_image",
        },
    ]
    try:
        async with session_factory() as session:
            result = await store_product(
                _request(all_images=all_images),
                BackgroundTasks(),
                session,
            )

            rows = (await session.execute(select(CollectedProduct))).scalars().all()

        assert result["success"] is True
        assert len(rows) == 1
        stored_images = json.loads(rows[0].all_images)
        assert stored_images == [
            {
                "url": "https://cbu01.alicdn.com/img/ibank/O1CN01real_!!2222387482083-0-cib.jpg",
                "source_role": "detail_image",
            }
        ]
    finally:
        await engine.dispose()


def test_store_product_request_accepts_large_valid_api_data_packet():
    large_detail_text = "净重650g 毛总750g " + ("详情图证据" * 30000)

    req = _request(
        api_data={
            "detailEvidencePacket": {
                "visible_text": large_detail_text,
                "detail_image_urls": ["https://cbu01.alicdn.com/img/detail.jpg"],
            },
            "imageCaptureSummary": {"total": 1},
        }
    )

    stored_api_data = json.loads(req.api_data)
    assert stored_api_data["detailEvidencePacket"]["visible_text"].startswith("净重650g 毛总750g")


def test_store_product_request_rejects_truncated_api_data_json():
    broken_json = '{"detailEvidencePacket":{"visible_text":"' + ("x" * 1000)

    with pytest.raises(ValidationError):
        _request(api_data=broken_json)


def test_browser_extension_popup_does_not_store_default_500g():
    popup_js = Path(__file__).resolve().parents[1] / "browser-extension" / "popup.js"

    source = popup_js.read_text(encoding="utf-8")

    assert "weight_g || 500" not in source
    assert "Number(product.weight_g || 500)" not in source


def test_collection_sources_do_not_store_default_min_order_or_weight():
    root = Path(__file__).resolve().parents[1]

    sources = {
        "browser-extension/content.js": root / "browser-extension" / "content.js",
        "browser-extension/popup.js": root / "browser-extension" / "popup.js",
        "app/routers/collection.py": root / "app" / "routers" / "collection.py",
        "app/routers/selection.py": root / "app" / "routers" / "selection.py",
        "app/templates/selection_test.html": root / "app" / "templates" / "selection_test.html",
    }
    combined = "\n".join(path.read_text(encoding="utf-8") for path in sources.values())

    assert "min_order||1" not in combined
    assert "min_order || 1" not in combined
    assert "Field(1, ge=1)" not in combined
    assert "dbp.weight_g or 500" not in combined
    assert "weight_g || 500" not in combined
    assert "s1_weight').value) || 500" not in combined


def test_browser_extension_keeps_script_scan_after_structured_detail_url():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "foundStructuredDetailUrl" in source
    assert "window.context" in source
    assert "if (foundStructuredDetailUrl) return urls;" not in source
    assert "Keep scanning scripts so current-offer detail entries can also be collected." in source
    assert source.index("window.context") < source.index("document.querySelectorAll('script')")


def test_browser_extension_captures_1688_product_pack_weight_facts():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "productPackInfo" in source
    assert "unitWeight" in source
    assert "productPackInfo.unitWeight" in source
    assert "productPackInfo.unitWeight)'" not in source
    assert "productPackInfo.unitWeight script" not in source
    assert "unitWeightKg * 1000" not in source
    assert "scriptUnitWeightKg * 1000" not in source


def test_server_side_extractors_do_not_trust_1688_product_pack_unit_weight():
    root = Path(__file__).resolve().parents[1]
    sources = {
        "app/services/playwright_extractor.py": root / "app" / "services" / "playwright_extractor.py",
        "app/routers/collection.py": root / "app" / "routers" / "collection.py",
    }
    combined = "\n".join(path.read_text(encoding="utf-8") for path in sources.values())

    assert "productPageInfo.unitWeight can be packaging/box weight" in combined
    assert "float(ppi['unitWeight']) * 1000" not in combined
    assert 'float(ppi["unitWeight"]) * 1000' not in combined
    assert "raw.weight_g = int(float(ppi['unitWeight'])" not in combined
    assert "result.weight_g = int(float(ppi['unitWeight'])" not in combined


def test_browser_extension_rejects_risky_weight_context_labels():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "riskyWeightContext" in source
    assert "商品件重尺" in source
    assert "箱装" in source
    assert "总量" in source
    assert "净重" in source


def test_browser_extension_captures_visible_min_order_fact_snapshot():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "collectMinOrderEvidence" in source
    assert "visibleFactSnapshot" in source
    assert "minOrderEvidence" in source
    assert "minOrderText" in source
    assert "(?:起批|起订|最小起订量|最少订购|min\\s*order)[^0-9]{0,12}" not in source
    assert "[^0-9¥￥$]" in source


def test_browser_extension_records_image_capture_summary_for_debugging():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "var capturedImages = captureAllImages();" in source
    assert "all_images: backendAllImages" in source
    assert "captureContextDataWithSpecs(capturedImages)" in source
    assert "function summarizeImageCapture(images)" in source
    assert "context.imageCaptureSummary = summarizeImageCapture(capturedImages || []);" in source
    assert "image_role_reason" in source


def test_browser_extension_distinguishes_detail_long_images_from_selling_point_images():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "detail_container_html_url" in source
    assert "tall_image_ratio" in source
    assert "selling_point_context" in source
    assert "selling_point_image" in source
    assert "优势" in source
    assert "场景" in source
    assert "功能" in source
    assert "tall_image_without_detail_source" in source
    assert "1688_detail_source_script_url" in source
    assert "[class*=\"module\"]" not in source
    assert "tps-\\d+-\\d+" in source
    assert "\\/tfs\\/" in source
    assert "220x220" in source
    assert "-0-tbvideo" in source
    assert "tall_spec_image_without_detail_source" in source
    assert "\\.svg" in source
    assert "-\\d+-tps-\\d+-\\d+" in source


def test_browser_extension_extracts_1688_description_detail_url_as_detail_source():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "function extract1688DescriptionDetailUrls()" in source
    assert "description.fields.detailUrl" in source
    assert "itemcdn.tmall.com/1688offer/" in source
    assert "replace(/\\\\\\//g, '/')" in source
    assert "function extractImageUrlsFromText(text)" in source
    assert "1688_description_detail_url" in source
    assert "reason.indexOf('1688_description_detail_url') >= 0" in source
    assert "fetchTextSync(detailUrl)" in source


def test_browser_extension_trims_backend_payload_without_dropping_detail_priority():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "BACKEND_LIMITS" in source
    assert "all_images: 90000" in source
    assert "page_html: 45000" in source
    assert "function serializeImagesForBackend(images)" in source
    assert "kept.length < 80" in source
    assert "role === 'detail_image') return 0" in source
    assert "role === 'sku_image') return 1" in source
    assert "role === 'selling_point_image') return 2" in source
    assert "all_images: backendAllImages" in source
    assert "api_data: backendApiData" in source


def test_browser_extension_serializes_api_data_as_valid_json_without_raw_substring():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "function serializeContextForBackend(context)" in source
    assert "JSON.stringify(context).substring(0, BACKEND_LIMITS.api_data)" not in source
    assert "api_data_truncated" in source
    assert "omittedFields" in source


def test_browser_extension_sync_diagnostics_include_endpoint_status_and_error():
    background_js = Path(__file__).resolve().parents[1] / "browser-extension" / "background.js"
    source = background_js.read_text(encoding="utf-8")

    assert "endpoint:" in source
    assert "status:" in source
    assert "error:" in source
    assert "attempts" in source


def test_browser_extension_collect_reports_backend_sync_failures():
    popup_js = Path(__file__).resolve().parents[1] / "browser-extension" / "popup.js"
    source = popup_js.read_text(encoding="utf-8")

    assert "COLLECT_CURRENT_OFFER_V2" in source
    assert "const collectResult = await chrome.runtime.sendMessage({" in source
    assert "const saveResult = await saveToCollection(product, { syncBackend: false });" in source
    assert "formatBackendSyncError(collectResult && collectResult.backendSync)" in source


def test_browser_extension_popup_ping_readiness_does_not_require_floating_button():
    root = Path(__file__).resolve().parents[1]
    popup_source = (root / "browser-extension" / "popup.js").read_text(encoding="utf-8")
    content_source = (root / "browser-extension" / "content.js").read_text(encoding="utf-8")

    assert "function isCollectorPingReady(ping)" in popup_source
    assert "ping.loaded || ping.success || ping.ready" in popup_source
    assert "ping && ping.loaded && ping.hasButton" not in popup_source
    assert "content_script_loaded_but_button_missing" not in popup_source
    assert "buildTag: COLLECTOR_BUILD_TAG" in content_source


def test_browser_extension_v2_routes_popup_collect_through_background_owner():
    root = Path(__file__).resolve().parents[1]
    background_source = (root / "browser-extension" / "background.js").read_text(encoding="utf-8")
    popup_source = (root / "browser-extension" / "popup.js").read_text(encoding="utf-8")

    assert "COLLECT_CURRENT_OFFER_V2" in background_source
    assert "function collectCurrentOfferV2(tabId)" in background_source
    assert "sendTabMessageWithTimeout(tabId, { type: 'GET_PRODUCT_DATA' }" in background_source
    assert "const backendSync = await syncToBackend(productData);" in background_source
    assert "visible_in_frontend" in background_source

    collect_body = popup_source.split("async function collectCurrentPage()", 1)[1].split(
        "\n// ─── 采集当前商品（手动模式）", 1
    )[0]
    collect_body = collect_body.split("\nasync function openImageSelectionAfterCollection()", 1)[0]
    assert "COLLECT_CURRENT_OFFER_V2" in collect_body
    assert "GET_PRODUCT_DATA" not in collect_body
    assert "syncProductToBackend" not in collect_body
    assert "saveToCollection(product, { syncBackend: false })" in collect_body


def test_browser_extension_content_script_does_not_direct_fetch_backend_store():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"
    source = content_js.read_text(encoding="utf-8")

    assert "function directSyncToBackend(productData)" not in source
    assert "/api/collection/store" not in source
    assert "background_result: backgroundResult" not in source
    assert "fallbackResult.fallback_used" not in source


def test_browser_extension_captures_detail_evidence_packet_for_ai_analysis():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "function captureDetailEvidencePacket()" in source
    assert "detail_evidence_packet: captureDetailEvidencePacket()" in source
    assert "visible_text" in source
    assert "detail_html" in source
    assert "detail_image_urls" in source
    assert "rendered_image_urls" in source
    assert "scroll_seen_image_urls" in source
    assert "scroll_seen_text_samples" in source
    assert "scroll_debug" in source
    assert "node_debug" in source
    assert "iframe_debug" in source
    assert "collectRenderedDocumentImages()" in source
    assert "window.__ozon_scroll_seen_images" in source
    assert "collectScrollableTargets()" in source
    assert "setTargetScroll(target" in source
    assert "重量未采集到明确事实" not in source
    assert "重量未在前台字段直接命中，已保留页面原始证据供后台分析" in source


def test_browser_extension_captures_open_shadow_dom_detail_evidence():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "function collectOpenShadowDomEvidence" in source
    assert "shadowRoot" in source
    assert "v-detail-o" in source
    assert "shadow_image_urls" in source
    assert "shadow_text_samples" in source
    assert "detail_fact_snippets" in source
    assert "shadow_dom_fact_snippet" in source
    assert "shadow_dom_detail_image_url" in source
    assert "shadow_dom_img_or_lazy_attribute" in source


def test_browser_extension_merges_detail_evidence_packet_images_into_all_images():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "function pushDetailEvidencePacketImages" in source
    assert "detail_evidence_packet_detail_image_urls" in source
    assert "detail_evidence_packet_rendered_image_urls" in source
    assert "detail_evidence_packet_scroll_seen_image_urls" in source
    assert "detail_evidence_packet_shadow_image_urls" in source


def test_browser_extension_preload_remeasures_dynamic_detail_scroll_height():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "for (var pass = 0; pass < 3; pass++)" in source
    assert "dynamic_pass" in source
    assert "height_stable" in source
    assert "captureShadowImagesAtCurrentScroll" in source
    assert "已采到插件本地，但没有写入平台库" in source
    assert "function formatBackendSyncError(result)" in source

def test_browser_extension_exposes_collector_diagnostics_for_runtime_breakpoints():
    root = Path(__file__).resolve().parents[1]
    content_source = (root / "browser-extension" / "content.js").read_text(encoding="utf-8")
    popup_source = (root / "browser-extension" / "popup.js").read_text(encoding="utf-8")

    assert "function buildCollectorDiagnostics(product, capturedImages)" in content_source
    assert "collector_diagnostics: collectorDiagnostics" in content_source
    assert "context.collectorDiagnostics = buildCollectorDiagnostics(null, capturedImages || []);" in content_source
    assert "window.__ozonLastCollectorDiagnostics = collectorDiagnostics;" in content_source
    assert "diagnostics: productData.collector_diagnostics" in content_source
    assert "detail_url_image_count" in content_source
    assert "detail_image_count" in content_source

    assert "function extractCollectorDiagnostics(product)" in popup_source
    assert "function formatCollectorDiagnostics(diagnostics)" in popup_source
    assert "const collectorDiagnostics = extractCollectorDiagnostics(product);" in popup_source
    assert "collector_diagnostics: collectorDiagnostics" in popup_source
    assert "formatCollectorDiagnostics(extractCollectorDiagnostics(product))" in popup_source
    assert "build=" in popup_source
    assert "detailUrl=" in popup_source


def test_selection_manual_static_contract_contains_image_evidence_action():
    source = (Path(__file__).resolve().parents[1] / "app" / "static" / "js" / "selection-manual.js").read_text(
        encoding="utf-8"
    )

    assert "fetchProductQueueViewModel" in source
    assert "fetchCollectorReviewPreviewViewModel" in source
    assert "fetchRealTestOperatorAcceptanceExportPreview" in source
    assert "/api/listing-preflight/candidate-queue/view-model/latest" in source
    assert "/api/collection/collector-review/view-model/preview" in source
    assert "/api/listing-preflight/real-test/operator-acceptance/export-preview" in source
    assert "ozon_api_called: false" in source
    assert "provider_called: false" in source
    assert "stock_write: false" in source
    assert "would_update_price: false" in source
    assert "would_update_stock: false" in source
    assert "runImageEvidenceAnalysis" not in source

    template = (Path(__file__).resolve().parents[1] / "app" / "templates" / "selection" / "manual.html").read_text(
        encoding="utf-8"
    )
    assert "/static/js/selection-manual.js?v=" in template
    assert "Ozon 上架工作台" in template
    assert "operator-shell" in template
    assert "listing-run-log" in template
    assert "real-test-operator-acceptance-export-panel" in template
    assert "不会调用 Ozon 写接口" in template
    assert "product-queue-view-model-panel" in template
    return

    assert "runImageEvidenceAnalysis" in source
    assert "/image-evidence" in source
    assert "loadExistingImageEvidence" in source
    assert "method: 'GET'" in source
    assert "loadExistingImageEvidence(productId)" in source
    assert "图片证据分析" in source
    assert "image-evidence-max" in source
    assert "AI 分析详情图" in source
    assert "selected_ai_images" in source
    assert "renderVisionFindings" in source
    assert "getVisionStatusMeta" in source
    assert "formatVisionStatusLabel" in source
    assert "AI 授权失败" in source
    assert "详情图已经准备好，但 MiniMax 返回 401" in source
    assert "授权失败" in source
    assert "toggleAuxiliaryPanel" in source

    template = (Path(__file__).resolve().parents[1] / "app" / "templates" / "selection" / "manual.html").read_text(
        encoding="utf-8"
    )
    assert "/static/js/selection-manual.js?v=" in template
    assert ".listing-workbench {\n    order: 3;" in template
    assert "#candidate-queue-panel" in template
    assert 'id="candidate-queue-content" class="auxiliary-panel-content" hidden' in template
    assert 'id="public-review-evidence-content" class="auxiliary-panel-content" hidden' in template
    assert "toggleAuxiliaryPanel('candidate-queue-content', this)" in template
    assert "toggleAuxiliaryPanel('public-review-evidence-content', this)" in template


def test_browser_extension_exposes_manual_image_asset_download_flow():
    root = Path(__file__).resolve().parents[1]
    content_source = (root / "browser-extension" / "content.js").read_text(encoding="utf-8")
    popup_source = (root / "browser-extension" / "popup.js").read_text(encoding="utf-8")
    popup_html = (root / "browser-extension" / "popup.html").read_text(encoding="utf-8")

    assert 'id="btn-image-assets"' in popup_html
    assert "重新扫描图片" in popup_html
    assert 'id="manual-image-assets"' in popup_html
    assert 'id="btn-save-image-assets"' in popup_html
    assert "GET_IMAGE_ASSETS" in content_source
    assert "function collectManualImageAssets()" in content_source
    assert ".de-description-detail img" in content_source
    assert "#detailContentContainer img" in content_source
    assert ".html-description img" in content_source
    assert "#dt-tab img" in content_source
    assert ".pc-sku-wrapper .prop-item-inner-wrapper" in content_source
    assert ".lib-video video" in content_source
    assert "GET_IMAGE_ASSETS" in popup_source
    assert "/image-assets" in popup_source
    assert "manual-image-assets" in popup_source
    assert "use_for_ai" in popup_source
    return

    assert 'id="btn-image-assets"' in popup_html
    assert "采集图片" in popup_html
    assert "GET_IMAGE_ASSETS" in content_source
    assert "function collectManualImageAssets()" in content_source
    assert ".de-description-detail img" in content_source
    assert "#detailContentContainer img" in content_source
    assert ".html-description img" in content_source
    assert "#dt-tab img" in content_source
    assert ".pc-sku-wrapper .prop-item-inner-wrapper" in content_source
    assert ".lib-video video" in content_source
    assert "GET_IMAGE_ASSETS" in popup_source
    assert "/image-assets" in popup_source
    assert "manual-image-assets" in popup_source
    assert "use_for_ai" in popup_source


def test_browser_extension_manual_image_assets_reads_1688_detail_shadow_dom():
    content_js = Path(__file__).resolve().parents[1] / "browser-extension" / "content.js"

    source = content_js.read_text(encoding="utf-8")

    assert "function collectManualImageAssets()" in source
    assert "collectManualDetailShadowAssets" in source
    assert "document.querySelectorAll('.html-description, v-detail-a')" in source
    assert "host.shadowRoot" in source
    assert "shadowRoot.querySelectorAll('img, source, video, [style]')" in source
    assert "addAsset(url, 'detail', 'detail shadowRoot'" in source
