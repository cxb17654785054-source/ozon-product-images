# -*- coding: utf-8 -*-
"""Static regressions for the operator-usable manual selection workbench."""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_TEMPLATE = BASE_DIR / "app" / "templates" / "selection" / "manual.html"
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"


def test_manual_workbench_exposes_operator_click_path_and_read_only_queue():
    html = MANUAL_TEMPLATE.read_text(encoding="utf-8")
    js = MANUAL_JS.read_text(encoding="utf-8")

    for container_id in (
        'id="intake-1688"',
        'id="product-queue"',
        'id="collector-review"',
        'id="manual-image-selection"',
        'id="listing-preflight-preview"',
        'id="dry-run-export-preview"',
        'id="real-test-operator-acceptance-export-panel"',
    ):
        assert container_id in html

    assert "Product 38 / PLATFORM-38" in html
    assert "READY_FOR_STOCK_ONLY" in html
    assert "生成本地采集预览" in html
    assert "/api/listing-preflight/candidate-queue/view-model/latest" in js
    assert "/api/collection/collector-review/view-model/preview" in js
    assert "/api/listing-preflight/real-test/operator-acceptance/export-preview" in js
    assert "ensureProduct38QueueItem" in js
    assert "buildProduct38FallbackViewModel" in js
    assert "不访问 1688" in js
    assert "不会发布，不会改价，不会改库存，不会调用 Ozon API" in js

    lowered = js.lower()
    assert "method: 'post'" not in lowered
    assert 'method: "post"' not in lowered
    assert "method: 'put'" not in lowered
    assert 'method: "put"' not in lowered
    assert "method: 'delete'" not in lowered
    assert 'method: "delete"' not in lowered
