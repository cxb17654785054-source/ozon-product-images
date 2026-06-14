# -*- coding: utf-8 -*-
"""Tests for DB-truth input selection in operator acceptance tools."""
from __future__ import annotations

from pathlib import Path
import json

from tools import run_operator_acceptance


def test_product_mapping_preserves_sku_risk_facts():
    product = run_operator_acceptance._product_from_mapping(
        {
            "id": 9,
            "needs_manual_selection": 1,
            "sku_yinliu_flags": json.dumps([True, False]),
        },
        fallback_id=99,
    )

    assert product.needs_manual_selection is True
    assert json.loads(product.sku_yinliu_flags) == [True, False]


def test_acceptance_products_default_to_db_truth_without_json_fallback(monkeypatch):
    json_calls = []
    monkeypatch.setattr(run_operator_acceptance, "load_db_products", lambda db_path, limit: ["db-product"])
    monkeypatch.setattr(
        run_operator_acceptance,
        "load_json_products",
        lambda paths, limit: json_calls.append((paths, limit)) or ["json-product"],
    )

    products = run_operator_acceptance.load_acceptance_products(
        Path("products.db"),
        [Path("legacy.json")],
        limit=12,
    )

    assert products == ["db-product"]
    assert json_calls == []


def test_acceptance_products_include_json_fallback_only_when_explicit(monkeypatch):
    monkeypatch.setattr(run_operator_acceptance, "load_db_products", lambda db_path, limit: ["db-product"])
    monkeypatch.setattr(
        run_operator_acceptance,
        "load_json_products",
        lambda paths, limit: ["json-product"],
    )

    products = run_operator_acceptance.load_acceptance_products(
        Path("products.db"),
        [Path("legacy.json")],
        limit=12,
        include_json_fallback=True,
    )

    assert products == ["db-product", "json-product"]
