# Task 11 — One-Click Listing FastAPI Route / Jinja2 Template (Dry-Run)

- status: COMPLETE (dry-run only)
- generated_at: 2026-06-26
- safety: `safe_to_publish=false`, no DB / SQL / Ozon / AI / OCR

## Goal

Wire the Task 10 `one_click_listing_ui_dry_run` into a FastAPI route `/one-click-listing/dry-run` and Jinja2 template `one_click_listing_dry_run.html`. The page shows the 5-step auto-healing chain, three routing panels, per-item healing traces, and aggregate summary. No per-item operator review is required.

## Implemented

- `app/routers/pages.py` — added route `/one-click-listing/dry-run`
- `app/templates/one_click_listing_dry_run.html` — Jinja2 template
- `tests/test_one_click_listing_page_dry_run.py` — 10 tests
- `docs/task11_one_click_listing_fastapi_route_dry_run.md` (this file)

## Contract

- `route`: `/one-click-listing/dry-run`
- `template`: `one_click_listing_dry_run.html`
- `source_ui`: `one_click_listing_ui_dry_run` (Task 10)

### Inputs (Fixture)

- `exception_queue_items`: 3 items (Product 11, 54, 77)
- `weight_evidence_fixtures`: per-product weight evidence

### Outputs

- HTML page with:
  - 5-step auto-healing chain visualization
  - Three panels: `publish_candidate_panel`, `exception_queue_panel`, `needs_more_evidence_panel`
  - Per-row `healing_steps` trace
  - Aggregate summary with counts
  - Operator summary with one-click explanation
  - Safety flags section
  - Forbidden actions section

## UI Behavior

- Operator sees the full 5-step auto-healing chain:
  1. gate_check
  2. evidence_diagnosis
  3. repair_plan
  4. publish_gate_recheck
  5. routing

- Three panels show routing results with counts.
- Product 54 appears with `7g / 7克 / 7 г` variants.
- `data-publish-allowed="false"` and `data-safe-to-publish="false"` on every row.
- No "authorize publish" button; no per-item manual review required.
- Operator attention items highlight feeding amount rejections.
- Aggregate summary shows `safe_to_publish_count=0` (always).

## Safety Confirmation

- `dry_run=true`
- `db_connection_opened=false`
- `sql_executed=false`
- `local_db_write_performed=false`
- `exception_queue_write_performed=false`
- `ozon_write_performed=false`
- `publish_performed=false`
- `safe_to_publish=false`
- `ai_api_called=false`
- `ocr_called=false`

No DB connection, no SQL, no local DB write, no exception queue write, no Ozon write, no publish, no AI/OCR/Vision call.

## Verification

- Task 11 tests: **10/10 passed**
- Regression: Task 7/8/9/10/11 chain tests (expected to pass)

## Next Phase

Still NOT real DB writes and NOT Ozon publish. Optional next step: operator walkthrough / production integration risk review. Real operations still require explicit human authorization.