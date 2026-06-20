# -*- coding: utf-8 -*-
"""Tests for deterministic 1688 collection fact enrichment."""
from __future__ import annotations

import json

from app.routers.collection import enrich_product_from_facts


def test_enriches_missing_dimensions_from_api_spec_snapshot():
    api_data = json.dumps(
        {
            "specSnapshot": {
                "pairs": [
                    {"key": "包装尺寸", "value": "100*200*300mm"},
                    {"key": "重量", "value": "42g"},
                ]
            }
        },
        ensure_ascii=False,
    )

    result = enrich_product_from_facts(
        req_weight_g=500,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[],
        api_data=api_data,
        page_html="",
    )

    assert result["length_cm"] == 10
    assert result["width_cm"] == 20
    assert result["height_cm"] == 30
    assert result["weight_g"] == 42


def test_preserves_positive_request_values():
    result = enrich_product_from_facts(
        req_weight_g=88,
        req_length_cm=11,
        req_width_cm=12,
        req_height_cm=13,
        req_sku_weights=[88],
        api_data='{"specSnapshot":{"text":"20 x 30 x 40 cm weight: 500g"}}',
        page_html="",
    )

    assert result["weight_g"] == 88
    assert result["length_cm"] == 11
    assert result["width_cm"] == 12
    assert result["height_cm"] == 13
    assert result["sku_weights"] == [88]


def test_enriches_labeled_dimensions_from_page_html():
    result = enrich_product_from_facts(
        req_weight_g=0,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[],
        api_data="",
        page_html="length: 15 cm width: 8 cm height: 3 cm netWeight: 0.2kg",
    )

    assert result["length_cm"] == 15
    assert result["width_cm"] == 8
    assert result["height_cm"] == 3
    assert result["weight_g"] == 200


def test_ignores_html_layout_width_and_height_attributes():
    result = enrich_product_from_facts(
        req_weight_g=42,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[],
        api_data="",
        page_html='<canvas width="100" height="40"></canvas><div style="width: 100%; height: 40px"></div>',
    )

    assert result["length_cm"] == 0
    assert result["width_cm"] == 0
    assert result["height_cm"] == 0


def test_enriches_dimensions_from_1688_size_weight_table_text():
    api_data = json.dumps(
        {
            "specSnapshot": {
                "text": (
                    "颜色 长(cm) 宽(cm) 高(cm) 体积(cm³) 重量(g) "
                    "不倒翁-羽毛款 4.50 5.50 5.50 438.625 42 "
                    "不倒翁-扭扭款 4.50 5.50 5.50 438.625 42"
                )
            }
        },
        ensure_ascii=False,
    )

    result = enrich_product_from_facts(
        req_weight_g=42,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[42, 42],
        api_data=api_data,
        page_html="",
    )

    assert result["length_cm"] == 4.5
    assert result["width_cm"] == 5.5
    assert result["height_cm"] == 5.5


def test_rejects_ambiguous_1688_packaging_weight_label_as_product_weight():
    result = enrich_product_from_facts(
        req_weight_g=0,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[],
        api_data="",
        page_html="包装信息 商品件重尺 重量(g) 2500 商品详情",
    )

    assert result["weight_g"] == 0
    assert result["sku_weights"] == []


def test_rejects_ambiguous_1688_packaging_chinese_unit_label_as_product_weight():
    result = enrich_product_from_facts(
        req_weight_g=0,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[],
        api_data="",
        page_html="包装信息 商品件重尺 重量(克) 2500 商品详情",
    )

    assert result["weight_g"] == 0


def test_rejects_product_pack_unit_weight_api_data_as_product_weight():
    api_data = json.dumps(
        {
            "contextFacts": {
                "productPackInfo": {
                    "fields": {
                        "unitWeight": "2.500",
                    }
                }
            }
        },
        ensure_ascii=False,
    )

    result = enrich_product_from_facts(
        req_weight_g=0,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[],
        api_data=api_data,
        page_html="",
    )

    assert result["weight_g"] == 0
    assert result["sku_weights"] == []


def test_rejects_spec_snapshot_weight_when_same_value_is_product_pack_unit_weight():
    api_data = json.dumps(
        {
            "contextFacts": {
                "productPackInfo": {"fields": {"unitWeight": "2.500"}},
            },
            "specSnapshot": {
                "text": "是否IP授权否\n重量(g)2500",
            },
        },
        ensure_ascii=False,
    )

    result = enrich_product_from_facts(
        req_weight_g=0,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[],
        api_data=api_data,
        page_html="",
    )

    assert result["weight_g"] == 0
    assert result["sku_weights"] == []


def test_enriches_weight_from_explicit_single_product_net_weight_label():
    result = enrich_product_from_facts(
        req_weight_g=0,
        req_length_cm=0,
        req_width_cm=0,
        req_height_cm=0,
        req_sku_weights=[],
        api_data="",
        page_html="详情参数 产品净重 650g 单品毛重 750g",
    )

    assert result["weight_g"] == 650
    assert result["sku_weights"] == [650]
