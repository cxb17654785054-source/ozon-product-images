# -*- coding: utf-8 -*-
"""Tests for AI/OCR-ready collected-product fact extraction packets."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.build_semiauto_ai_fact_extraction_packets import build_semiauto_ai_fact_extraction_packets


def _init_db(path: Path) -> None:
    with sqlite3.connect(path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                name text,
                price_cny real,
                weight_g real,
                length_cm real,
                width_cm real,
                height_cm real,
                min_order integer,
                supplier text,
                url_1688 text,
                main_image text,
                images text,
                all_images text,
                description text,
                rich_description text,
                page_html text,
                api_data text,
                sku_options text,
                sku_prices text,
                sku_weights text
            )
            """
        )


def test_builds_ai_packet_with_full_raw_evidence_and_image_ocr_queue(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "ai_fact_extraction_packets.json"
    gap_report_path = tmp_path / "gap_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        con.execute(
            """
            insert into collected_products (
                id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
                min_order, supplier, url_1688, main_image, images, all_images,
                description, rich_description, page_html, api_data, sku_options,
                sku_prices, sku_weights
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                47,
                "宠物慢食碗 400ml",
                35,
                125,
                0,
                0,
                0,
                50,
                "温州供应商",
                "https://detail.1688.com/offer/47.html",
                "https://cbu01.alicdn.com/img/main.jpg",
                json.dumps(["https://cbu01.alicdn.com/img/main.jpg"], ensure_ascii=False),
                json.dumps(
                    [
                        {
                            "url": "https://cbu01.alicdn.com/img/detail-size-table.jpg",
                            "source_role": "detail_image",
                            "natural_width": 790,
                            "natural_height": 3000,
                            "dom_context": "offer-detail description",
                        },
                        {
                            "url": "https://cbu01.alicdn.com/img/selling-point.jpg",
                            "source_role": "selling_point_image",
                            "natural_width": 790,
                            "natural_height": 790,
                            "dom_context": "feature 卖点",
                        },
                    ],
                    ensure_ascii=False,
                ),
                "材质 PP，规格 400ml",
                "详情图展示包装尺寸",
                "商品件重尺 重量(g) 125，50个起批，规格 400ml",
                json.dumps({"visibleFactSnapshot": {"minOrderText": "50个起批"}}, ensure_ascii=False),
                json.dumps(["400ml"], ensure_ascii=False),
                json.dumps([35], ensure_ascii=False),
                json.dumps([125], ensure_ascii=False),
            ),
        )

    report = build_semiauto_ai_fact_extraction_packets(
        db_path=db_path,
        output_path=output_path,
        gap_report_path=gap_report_path,
    )

    assert report["status"] == "packets_ready_for_ai_or_ocr_review"
    assert report["packet_count"] == 1
    packet = report["packets"][0]
    assert packet["product_id"] == 47
    assert packet["recommended_processors"] == ["ocr_detail_images", "ai_fact_extraction"]
    assert packet["current_missing_facts"] == ["length_cm", "width_cm", "height_cm"]
    assert "400ml" in packet["negative_hints"]["capacity_terms_not_dimensions"]
    assert "https://cbu01.alicdn.com/img/detail-size-table.jpg" in packet["raw_evidence"]["image_urls"]
    assert packet["raw_evidence"]["image_sources"]["main_images"] == ["https://cbu01.alicdn.com/img/main.jpg"]
    assert packet["raw_evidence"]["image_sources"]["gallery_images"] == []
    assert packet["raw_evidence"]["image_sources"]["detail_images"] == [
        "https://cbu01.alicdn.com/img/detail-size-table.jpg"
    ]
    assert packet["raw_evidence"]["image_sources"]["selling_point_images"] == [
        "https://cbu01.alicdn.com/img/selling-point.jpg"
    ]
    assert packet["raw_evidence"]["page_html_excerpt"].startswith("商品件重尺")
    assert packet["extraction_contract"]["direct_db_write_allowed"] is False
    assert "source_note" in packet["expected_output_schema"]["required_fields"]
    assert output_path.exists()


def test_main_and_gallery_images_do_not_become_detail_images_without_metadata(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "ai_fact_extraction_packets.json"
    gap_report_path = tmp_path / "gap_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        con.execute(
            """
            insert into collected_products (
                id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
                min_order, supplier, url_1688, main_image, images, all_images,
                description, rich_description, page_html, api_data, sku_options,
                sku_prices, sku_weights
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                48,
                "宠物玩具",
                20,
                0,
                0,
                0,
                0,
                1,
                "供应商",
                "https://detail.1688.com/offer/48.html",
                "https://cbu01.alicdn.com/img/main.jpg",
                json.dumps(["https://cbu01.alicdn.com/img/gallery.jpg"], ensure_ascii=False),
                json.dumps(["https://cbu01.alicdn.com/img/unknown.jpg"], ensure_ascii=False),
                "",
                "",
                "",
                "",
                "[]",
                "[]",
                "[]",
            ),
        )

    report = build_semiauto_ai_fact_extraction_packets(
        db_path=db_path,
        output_path=output_path,
        gap_report_path=gap_report_path,
    )

    sources = report["packets"][0]["raw_evidence"]["image_sources"]
    assert sources["main_images"] == ["https://cbu01.alicdn.com/img/main.jpg"]
    assert sources["gallery_images"] == ["https://cbu01.alicdn.com/img/gallery.jpg"]
    assert sources["detail_images"] == []
    assert sources["unknown_images"] == ["https://cbu01.alicdn.com/img/unknown.jpg"]


def test_tall_selling_or_gallery_images_do_not_become_detail_images(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "ai_fact_extraction_packets.json"
    gap_report_path = tmp_path / "gap_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        con.execute(
            """
            insert into collected_products (
                id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
                min_order, supplier, url_1688, main_image, images, all_images,
                description, rich_description, page_html, api_data, sku_options,
                sku_prices, sku_weights
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                49,
                "宠物360旋转漏食盘",
                28,
                0,
                0,
                0,
                0,
                1,
                "供应商",
                "https://detail.1688.com/offer/49.html",
                "https://cbu01.alicdn.com/img/main.jpg",
                "[]",
                json.dumps(
                    [
                        {
                            "url": "https://cbu01.alicdn.com/img/tall-selling.jpg",
                            "source_role": "unknown_image",
                            "natural_width": 750,
                            "natural_height": 2600,
                            "dom_context": "carousel gallery 卖点 feature",
                            "image_role_reason": "tall_image_without_detail_source",
                        },
                        {
                            "url": "https://cbu01.alicdn.com/img/spec-detail.jpg",
                            "source_role": "unknown_image",
                            "natural_width": 750,
                            "natural_height": 2600,
                            "dom_context": "参数 净重 毛重 尺寸",
                            "image_role_reason": "tall_spec_image_ratio",
                        },
                    ],
                    ensure_ascii=False,
                ),
                "",
                "",
                "",
                "",
                "[]",
                "[]",
                "[]",
            ),
        )

    report = build_semiauto_ai_fact_extraction_packets(
        db_path=db_path,
        output_path=output_path,
        gap_report_path=gap_report_path,
    )

    sources = report["packets"][0]["raw_evidence"]["image_sources"]
    assert "https://cbu01.alicdn.com/img/tall-selling.jpg" in sources["selling_point_images"]
    assert "https://cbu01.alicdn.com/img/tall-selling.jpg" not in sources["detail_images"]
    assert sources["detail_images"] == []
    assert "https://cbu01.alicdn.com/img/spec-detail.jpg" in sources["unknown_images"]


def test_low_value_thumbnails_and_platform_icons_are_excluded_from_image_sources(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "ai_fact_extraction_packets.json"
    gap_report_path = tmp_path / "gap_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        con.execute(
            """
            insert into collected_products (
                id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
                min_order, supplier, url_1688, main_image, images, all_images,
                description, rich_description, page_html, api_data, sku_options,
                sku_prices, sku_weights
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                50,
                "宠物慢食碗",
                28,
                0,
                0,
                0,
                0,
                1,
                "供应商",
                "https://detail.1688.com/offer/50.html",
                "",
                "[]",
                json.dumps(
                    [
                        {
                            "url": "https://img.alicdn.com/imgextra/i1/demo-2-tps-32-32.png",
                            "source_role": "detail_image",
                            "image_role_reason": "1688_detail_source_url",
                        },
                        {
                            "url": "https://cbu01.alicdn.com/img/ibank/demo-0-cib.220x220.jpg",
                            "source_role": "detail_image",
                            "image_role_reason": "1688_detail_source_url",
                        },
                        {
                            "url": "https://cbu01.alicdn.com/img/ibank/demo-0-cib.search.jpg",
                            "source_role": "detail_image",
                            "image_role_reason": "1688_detail_source_url",
                        },
                        {
                            "url": "https://cbu01.alicdn.com/img/ibank/real-detail-0-cib.jpg",
                            "source_role": "detail_image",
                            "image_role_reason": "1688_detail_source_url",
                        },
                    ],
                    ensure_ascii=False,
                ),
                "",
                "",
                "",
                "",
                "[]",
                "[]",
                "[]",
            ),
        )

    report = build_semiauto_ai_fact_extraction_packets(
        db_path=db_path,
        output_path=output_path,
        gap_report_path=gap_report_path,
    )

    sources = report["packets"][0]["raw_evidence"]["image_sources"]
    assert sources["detail_images"] == ["https://cbu01.alicdn.com/img/ibank/real-detail-0-cib.jpg"]
    assert all("tps-32-32" not in url for bucket in sources.values() for url in bucket)
    assert all(".220x220." not in url and ".search." not in url for bucket in sources.values() for url in bucket)


def test_detail_images_with_different_1688_owner_id_are_not_hard_fact_sources(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "ai_fact_extraction_packets.json"
    gap_report_path = tmp_path / "gap_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        con.execute(
            """
            insert into collected_products (
                id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
                min_order, supplier, url_1688, main_image, images, all_images,
                description, rich_description, page_html, api_data, sku_options,
                sku_prices, sku_weights
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                38,
                "宠物360旋转漏食盘",
                28,
                0,
                0,
                0,
                0,
                1,
                "供应商",
                "https://detail.1688.com/offer/1054312269671.html",
                "https://cbu01.alicdn.com/img/ibank/O1CN-main_!!2222387482083-0-cib.jpg",
                json.dumps(
                    [
                        "https://cbu01.alicdn.com/img/ibank/O1CN-gallery_!!2222387482083-0-cib.jpg",
                    ]
                ),
                json.dumps(
                    [
                        {
                            "url": "https://cbu01.alicdn.com/img/ibank/O1CN-wrong-detail_!!2217608093266-0-cib.jpg",
                            "source_role": "detail_image",
                            "image_role_reason": "1688_detail_source_url",
                            "selection_reason": "1688_description_detail_url",
                        },
                        {
                            "url": "https://cbu01.alicdn.com/cms/upload/2016/926/836/2638629_532208266.png",
                            "source_role": "detail_image",
                            "image_role_reason": "1688_detail_source_url",
                            "selection_reason": "1688_description_detail_url",
                        },
                        {
                            "url": "https://cbu01.alicdn.com/img/ibank/O1CN-real-detail_!!2222387482083-0-cib.jpg",
                            "source_role": "detail_image",
                            "image_role_reason": "1688_detail_source_url",
                            "selection_reason": "1688_description_detail_url",
                        },
                    ],
                    ensure_ascii=False,
                ),
                "",
                "",
                "",
                "",
                "[]",
                "[]",
                "[]",
            ),
        )

    report = build_semiauto_ai_fact_extraction_packets(
        db_path=db_path,
        output_path=output_path,
        gap_report_path=gap_report_path,
    )

    sources = report["packets"][0]["raw_evidence"]["image_sources"]
    assert sources["detail_images"] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-real-detail_!!2222387482083-0-cib.jpg"
    ]
    assert "https://cbu01.alicdn.com/img/ibank/O1CN-wrong-detail_!!2217608093266-0-cib.jpg" in sources[
        "unknown_images"
    ]
    assert all("/cms/upload/" not in url for bucket in sources.values() for url in bucket)


def test_detail_evidence_packet_images_become_ocr_candidates_without_classified_detail_images(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "ai_fact_extraction_packets.json"
    gap_report_path = tmp_path / "gap_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        con.execute(
            """
            insert into collected_products (
                id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
                min_order, supplier, url_1688, main_image, images, all_images,
                description, rich_description, page_html, api_data, sku_options,
                sku_prices, sku_weights
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                38,
                "宠物360旋转漏食盘",
                28,
                0,
                0,
                0,
                0,
                1,
                "供应商",
                "https://detail.1688.com/offer/1054312269671.html",
                "https://cbu01.alicdn.com/img/ibank/O1CN-main_!!2222387482083-0-cib.jpg",
                json.dumps(["https://cbu01.alicdn.com/img/ibank/O1CN-gallery_!!2222387482083-0-cib.jpg"]),
                "[]",
                "",
                "",
                "",
                json.dumps(
                    {
                        "detailEvidencePacket": {
                            "detail_image_urls": [
                                "https://img.alicdn.com/imgextra/i1/O1CN-icon_!!6000000001111-2-tps-64-64.png",
                                "https://cbu01.alicdn.com/img/ibank/O1CN-wrong_!!2217608093266-0-cib.jpg",
                                "https://cbu01.alicdn.com/img/ibank/O1CN-real-detail_!!2222387482083-0-cib.jpg",
                                "https://cbu01.alicdn.com/img/ibank/O1CN-thumb_!!2222387482083-0-cib.jpg_sum.jpg",
                            ],
                            "rendered_image_urls": [
                                {
                                    "url": "https://cbu01.alicdn.com/img/ibank/O1CN-rendered_!!2222387482083-0-cib.jpg_.webp",
                                    "width": 800,
                                    "height": 800,
                                    "context": "od-gallery-list",
                                }
                            ],
                        }
                    },
                    ensure_ascii=False,
                ),
                "[]",
                "[]",
                "[]",
            ),
        )

    report = build_semiauto_ai_fact_extraction_packets(
        db_path=db_path,
        output_path=output_path,
        gap_report_path=gap_report_path,
    )

    sources = report["packets"][0]["raw_evidence"]["image_sources"]
    assert sources["detail_images"] == []
    assert sources["detail_evidence_images"] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-real-detail_!!2222387482083-0-cib.jpg",
        "https://cbu01.alicdn.com/img/ibank/O1CN-rendered_!!2222387482083-0-cib.jpg",
    ]
    assert "https://cbu01.alicdn.com/img/ibank/O1CN-wrong_!!2217608093266-0-cib.jpg" in sources[
        "unknown_images"
    ]
    assert all("tps-64-64" not in url and "_sum." not in url for bucket in sources.values() for url in bucket)
