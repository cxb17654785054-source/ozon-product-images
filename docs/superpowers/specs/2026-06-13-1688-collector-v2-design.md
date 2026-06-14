# 1688 Collector V2 Design

Date: 2026-06-13
Status: design approved for planning, not implemented

## Problem

The current 1688 collection plugin has too many owners for the same action.

- `content.js` extracts page data, owns page buttons, writes local collection state, and can trigger backend sync.
- `popup.js` also owns collection state, builds backend payloads, and runs batch sync.
- `background.js` also has a backend sync path through `SYNC_TO_BACKEND`.
- The backend already refreshes `updated_at` on idempotent replay, but the frontend list still sorts by `collected_at`, so a successful recollection can stay invisible in the product list.

This creates the exact failure mode the operator is seeing: the page can say collection happened, the backend can receive or refresh a product, but the frontend does not reliably show the newest collection result.

## Goals

1. Make one collect click produce one backend write path.
2. Keep all secrets and 1688 official or third-party API calls on the backend.
3. Keep collection intake wide: incomplete facts are accepted as raw evidence.
4. Keep listing and preflight strict: dimensions, weight, min order, and logistics facts still require trusted evidence before they can unblock listing.
5. Make every collect result visible and diagnosable from the popup, backend response, DB timestamps, and frontend list.

## Non-Goals

- No live Ozon publish, price, stock, warehouse, account, or upload mutation.
- No Chrome cookie, token, localStorage, sessionStorage, API key, or password reading.
- No attempt to bypass 1688 anti-bot controls.
- No direct API signing or API key storage in the Chrome extension.
- No broad rewrite of listing preflight, OCR, vision, Ozon category mapping, or pricing logic.

## Selected Approach

Use a Collector V2 boundary with a single source of truth:

- Content script captures page evidence only.
- Background service worker owns backend sync only.
- Popup owns UI state only.
- Backend owns normalization, API fallback, idempotency, persistence, and diagnostics.
- Frontend collection list sorts by latest visible activity: `coalesce(updated_at, collected_at)` descending.

This keeps the browser extension small enough to reason about while preserving the useful page evidence already present in the current extractor.

## Public Research Applied

Public 1688 collection approaches fall into three useful patterns:

- API provider pattern: structured item detail APIs are stable for product fields, but should be called server-side because they require secrets.
- Browser automation pattern: Selenium or Playwright can batch collect pages with a real browser profile, but this is heavier than the current manual-open-page workflow.
- Browser extension pattern: best for a human-opened product detail page because it can capture page-rendered evidence and operator-visible state.

Collector V2 combines these patterns by using the extension for current-page evidence and the backend for structured API enrichment.

## Component Responsibilities

### Content Script

The content script may:

- Detect supported 1688 offer pages.
- Extract `offerId`, canonical URL, title, visible prices, SKU evidence, image evidence, detail URL evidence, seller text, and page diagnostics.
- Return a single capture object through `GET_PRODUCT_DATA` or the V2 equivalent.
- Expose a readiness ping with a build tag and button state.

The content script must not:

- Own `chrome.storage.local.collection` as a source of truth.
- Decide whether a product is ready for listing.
- Call backend store endpoints directly.
- Run official or third-party API signing.

### Background Service Worker

The background worker may:

- Receive one V2 collect message from popup or page button.
- Call the content script once for a capture payload.
- Send one request to the backend store endpoint.
- Return the backend result and transport diagnostics to the popup.

The background worker must be the only extension file that writes to the backend.

### Popup

The popup may:

- Start collection for the active tab.
- Display backend success, replay, timestamps, product id, and diagnostics.
- Display explicit failure when content capture succeeds but backend sync fails.

The popup must not:

- Maintain a divergent local product collection as the authoritative state.
- Build a separate backend payload shape that differs from the background path.
- Hide backend sync failure behind a generic "collected" message.

### Backend

The backend may:

- Accept a raw page capture payload from the extension.
- Normalize and store it through the existing collection persistence model.
- Extract or verify `offerId` from URL and payload.
- Enrich with `app.services.ali1688_detail_api` when configured.
- Store API fallback results under `api_data`.
- Redact request secrets in diagnostics.
- Return explicit persistence and visibility metadata.

Backend response shape should include:

```json
{
  "success": true,
  "product_id": 38,
  "offer_id": "1054312269671",
  "canonical_url": "https://detail.1688.com/offer/1054312269671.html",
  "idempotent_replay": true,
  "collected_at": "2026-06-13T00:00:00Z",
  "updated_at": "2026-06-13T00:01:00Z",
  "visible_in_frontend": true,
  "diagnostics": {
    "collector_build_tag": "collector-v2",
    "backend_sync_path": "background",
    "ali_detail_provider": "disabled",
    "fact_gaps": ["weight_g"]
  }
}
```

### Frontend Collection List

The product list must sort by latest activity:

```sql
coalesce(updated_at, collected_at) desc
```

This makes idempotent replay visible immediately after recollection.

## Data Flow

```mermaid
flowchart LR
  A["Popup or page button"] --> B["Background: collect active offer"]
  B --> C["Content script: capture page evidence"]
  C --> B
  B --> D["Backend: store collection"]
  D --> E["Backend: optional 1688 detail API fallback"]
  E --> D
  D --> F["SQLite collected_products"]
  D --> B
  B --> A
  F --> G["Frontend collection list ordered by latest activity"]
```

## Evidence Model

Collection stores evidence, not final listing truth.

Trusted listing facts still come from validated downstream sources. For example:

- Structured SKU weights may repair `weight_g` only when represented as explicit per-SKU objects.
- Detail images can feed OCR or vision only when classified as current-product detail evidence.
- Main, gallery, selling-point, and unknown images can support content understanding, but cannot directly unblock hard logistics facts.
- API fallback fields are evidence until validators promote them.

## Migration Plan

1. Add a narrow backend regression for collection list ordering by `updated_at`.
2. Fix backend list ordering.
3. Add a V2 extension message contract while keeping old extractor functions reusable.
4. Route popup collection through background only.
5. Remove or disable direct backend sync from content script.
6. Stop treating `chrome.storage.local.collection` as authoritative; keep it only as optional transient UI cache if needed.
7. Return and display backend result metadata in popup.
8. Run focused backend tests and JS syntax checks.

## Validation Conditions

Implementation is complete only when all of these are true:

- Recollecting the same 1688 offer updates one DB row and refreshes `updated_at`.
- `/api/collection/products` returns the recollected row first.
- One collect click produces one backend store request path.
- Popup shows `product_id`, replay state, backend success or exact backend failure.
- API fallback remains backend-only and environment-variable configured.
- Missing price, dimensions, weight, supplier, image, or logistics facts do not block raw collection.
- Downstream preflight still blocks listing when trusted hard facts are missing.
- Focused tests pass:
  - `tests/test_collection_store_idempotency.py`
  - `tests/test_ali1688_detail_api.py`
  - a new list-ordering regression
- JS syntax checks pass:
  - `node --check browser-extension/content.js`
  - `node --check browser-extension/popup.js`
  - `node --check browser-extension/background.js`

## Self-Review

- No unfinished requirements remain.
- The design keeps the selected boundary consistent across extension, backend, and frontend.
- Scope is limited to the collection plugin, collection backend response, and frontend collection visibility.
- Safety constraints are explicit: no Ozon writes, no secret exposure, and no browser storage credential reads.
