# 1688 Collector Image Evidence v2.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a manual backend workflow that downloads 1688 product images, classifies image roles, selects only detail-image candidates for limited AI evidence analysis, and exposes the result in the collection UI.

**Architecture:** Keep collection intake broad and move image evidence into a separate service. The service reads existing `CollectedProduct` image fields, writes a local manifest under `data/collection_images/{product_id}/`, and returns source-bound evidence metadata without directly mutating product facts.

**Tech Stack:** FastAPI, SQLAlchemy async sessions, stdlib JSON/pathlib/hashlib, `httpx` for image download, existing Jinja/static JS frontend, pytest.

---

## File Structure

- Create `app/services/collection_image_evidence.py`
  - Normalize URLs from `main_image`, `images`, `sku_images`, `all_images`, and `api_data`.
  - Classify images as `main`, `gallery`, `sku`, `detail`, or `unknown`.
  - Download allowed remote images into `data/collection_images/{product_id}/`.
  - Write `manifest.json`.
  - Select capped AI candidates from detail images only.
- Modify `app/routers/collection.py`
  - Add request model and `POST /api/collection/products/{product_id}/image-evidence`.
  - Return manifest summary, counts, selected detail images, and a blocker when detail images are missing.
- Modify `app/static/js/selection-manual.js`
  - Add manual `图片证据分析` button.
  - Add `runImageEvidenceAnalysis(productId)` and render evidence status in the detail panel.
- Create `tests/test_collection_image_evidence.py`
  - Unit tests for classification, detail-only candidate selection, no-detail blocker, and fake-download manifest writing.
- Modify `tests/test_collection_store_idempotency.py`
  - Add a lightweight static frontend/API string regression for the new button and endpoint.

## Completion Criteria

- Detail images are preferred and capped for AI candidate selection.
- Main/gallery/SKU images are downloaded as evidence but not selected for AI when no detail images exist.
- Missing detail images returns a clear blocker and does not call AI.
- Manifest contains source URL, source field, role, local path/status, and counts.
- Frontend exposes a manual button and displays the latest evidence summary.
- Focused pytest commands pass.

### Task 1: Service Tests

**Files:**
- Create: `tests/test_collection_image_evidence.py`
- Later create: `app/services/collection_image_evidence.py`

- [ ] **Step 1: Write failing classification and selection tests**

```python
from pathlib import Path

import pytest

from app.models.collected_product import CollectedProduct
from app.services.collection_image_evidence import (
    build_image_evidence_manifest,
    collect_image_candidates,
    select_ai_image_candidates,
)


def test_collects_dedupes_and_classifies_detail_images_first(tmp_path: Path):
    product = CollectedProduct(
        id=42,
        name="pet feeder",
        main_image="https://cbu01.alicdn.com/img/main.jpg",
        images='["https://cbu01.alicdn.com/img/gallery.jpg"]',
        sku_images='["https://cbu01.alicdn.com/img/sku.jpg"]',
        all_images="""[
            {"url":"https://cbu01.alicdn.com/img/detail-1.jpg","source_role":"detail_image","natural_width":790,"natural_height":1800},
            {"url":"https://cbu01.alicdn.com/img/detail-1.jpg","source_role":"detail_image","natural_width":790,"natural_height":1800}
        ]""",
        api_data='{"detailEvidencePacket":{"detail_image_urls":["https://cbu01.alicdn.com/img/detail-2.jpg"]}}',
    )

    candidates = collect_image_candidates(product)
    urls = [item.url for item in candidates]

    assert urls == [
        "https://cbu01.alicdn.com/img/main.jpg",
        "https://cbu01.alicdn.com/img/gallery.jpg",
        "https://cbu01.alicdn.com/img/sku.jpg",
        "https://cbu01.alicdn.com/img/detail-1.jpg",
        "https://cbu01.alicdn.com/img/detail-2.jpg",
    ]
    assert [item.role for item in select_ai_image_candidates(candidates, max_images=2)] == ["detail", "detail"]
```

- [ ] **Step 2: Run the test to verify RED**

Run: `pytest tests/test_collection_image_evidence.py::test_collects_dedupes_and_classifies_detail_images_first -q`

Expected: FAIL because `app.services.collection_image_evidence` does not exist.

- [ ] **Step 3: Write no-detail blocker test**

```python
def test_manifest_blocks_ai_when_no_detail_images(tmp_path: Path):
    product = CollectedProduct(
        id=43,
        name="only sku",
        main_image="https://cbu01.alicdn.com/img/main.jpg",
        sku_images='["https://cbu01.alicdn.com/img/sku.jpg"]',
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=8)

    assert manifest["counts"]["detail"] == 0
    assert manifest["selected_ai_images"] == []
    assert manifest["blocker"] == "detail_images_missing"
```

- [ ] **Step 4: Run the test to verify RED**

Run: `pytest tests/test_collection_image_evidence.py::test_manifest_blocks_ai_when_no_detail_images -q`

Expected: FAIL because the service does not exist.

### Task 2: Minimal Image Evidence Service

**Files:**
- Create: `app/services/collection_image_evidence.py`
- Test: `tests/test_collection_image_evidence.py`

- [ ] **Step 1: Implement candidate extraction, role classification, and manifest selection**

Implement:
- `ImageCandidate`
- `collect_image_candidates(product)`
- `select_ai_image_candidates(candidates, max_images)`
- `build_image_evidence_manifest(product, base_dir, download, max_ai_images, fetcher=None)`

Key behavior:
- Parse JSON safely.
- Deduplicate by normalized URL.
- Treat `source_role` values containing `detail` as role `detail`.
- Extract `api_data.detailEvidencePacket.detail_image_urls`.
- Only role `detail` can be selected for AI.

- [ ] **Step 2: Run service tests**

Run: `pytest tests/test_collection_image_evidence.py -q`

Expected: PASS for classification and no-detail blocker.

### Task 3: Download Manifest Test

**Files:**
- Modify: `tests/test_collection_image_evidence.py`
- Modify: `app/services/collection_image_evidence.py`

- [ ] **Step 1: Write failing fake-download test**

```python
def test_download_writes_manifest_and_records_status(tmp_path: Path):
    product = CollectedProduct(
        id=44,
        name="downloadable",
        all_images='[{"url":"https://cbu01.alicdn.com/img/detail.jpg","source_role":"detail_image"}]',
    )

    def fake_fetch(url: str) -> tuple[bytes, str]:
        return b"fake-image-bytes", "image/jpeg"

    manifest = build_image_evidence_manifest(product, tmp_path, download=True, max_ai_images=8, fetcher=fake_fetch)

    assert manifest["items"][0]["download_status"] == "downloaded"
    assert Path(manifest["items"][0]["local_path"]).exists()
    assert (tmp_path / "44" / "manifest.json").exists()
```

- [ ] **Step 2: Run the test to verify RED**

Run: `pytest tests/test_collection_image_evidence.py::test_download_writes_manifest_and_records_status -q`

Expected: FAIL until download writing is implemented.

- [ ] **Step 3: Implement download writing**

Add URL host allowlist, deterministic file names, `manifest.json` writing, and per-image error recording.

- [ ] **Step 4: Run service tests**

Run: `pytest tests/test_collection_image_evidence.py -q`

Expected: PASS.

### Task 4: API Route

**Files:**
- Modify: `app/routers/collection.py`
- Test: existing route wiring through import/static checks unless an async API fixture is already cheap to reuse.

- [ ] **Step 1: Add route request model and endpoint**

Add:
- `ImageEvidenceRequest`
- `POST /api/collection/products/{product_id}/image-evidence`

Behavior:
- 404 when product missing.
- Calls `build_image_evidence_manifest(product, Path("data/collection_images"), download=req.download, max_ai_images=req.max_ai_images)`.
- Returns `success`, `product_id`, `manifest_path`, `counts`, `selected_ai_images`, and `blocker`.

- [ ] **Step 2: Run import check**

Run: `python -m pytest tests/test_collection_image_evidence.py -q`

Expected: PASS and router imports cleanly through normal test import path.

### Task 5: Frontend Manual Button

**Files:**
- Modify: `app/static/js/selection-manual.js`
- Modify: `tests/test_collection_store_idempotency.py`

- [ ] **Step 1: Write failing static regression**

Add assertions that `selection-manual.js` contains:
- `runImageEvidenceAnalysis`
- `/image-evidence`
- `图片证据分析`

- [ ] **Step 2: Run regression to verify RED**

Run: `pytest tests/test_collection_store_idempotency.py::test_selection_manual_static_contract_contains_image_evidence_action -q`

Expected: FAIL until the button/function exist.

- [ ] **Step 3: Implement frontend button, function, and renderer**

Add:
- `let imageEvidenceResult = null;`
- Reset it on `selectProduct`.
- Button in `renderProductDetail`.
- `renderImageEvidence(result)`.
- `runImageEvidenceAnalysis(productId)` calls `POST /api/collection/products/${productId}/image-evidence` with `{ download: true, max_ai_images: 8, run_ai: false }`.

- [ ] **Step 4: Run frontend static regression**

Run: `pytest tests/test_collection_store_idempotency.py::test_selection_manual_static_contract_contains_image_evidence_action -q`

Expected: PASS.

### Task 6: Final Verification

**Files:**
- All touched files.

- [ ] **Step 1: Run focused tests**

Run:
- `pytest tests/test_collection_image_evidence.py -q`
- `pytest tests/test_collection_store_idempotency.py -q`

Expected: PASS.

- [ ] **Step 2: Report verification**

Report exact commands, pass/fail status, and any skipped broader checks.
