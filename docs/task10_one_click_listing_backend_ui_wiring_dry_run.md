# Task 10 — One-Click Listing Backend UI Wiring (Dry-Run)

- status: COMPLETE (dry-run only)
- generated_at: 2026-06-26
- safety: `safe_to_publish=false`, no DB / SQL / Ozon / AI / OCR

## Goal

Wire the Task 9 `one_click_listing_auto_healing_dry_run` chain output into an
operator-visible backend UI surface. The UI shows the auto-healing chain steps,
three routing panels, and per-item healing traces. No per-item operator review
is required.

## Implemented

- `tools/build_one_click_listing_ui_dry_run.py`
- `tests/test_build_one_click_listing_ui_dry_run.py`
- `docs/task10_one_click_listing_backend_ui_wiring_dry_run.md` (this file)

## Contract

- `ui_surface_name`: `one_click_listing_ui_dry_run`
- `mode`: `one_click_listing_ui_dry_run`
- `source_chain`: `one_click_listing_auto_healing_dry_run`
- `trigger`: `one_click_listing`

### Inputs

- `chain_result`: Task 9 dry-run chain output (optional; if omitted, calls Task 9)
- `exception_queue_items`: raw exception queue items (passed to Task 9 if chain_result not provided)
- `weight_evidence_fixtures`: per-product evidence fixtures

### Outputs

- `panels`:
  - `publish_candidate_panel`: items routed to `publish_gate_ready`
  - `exception_queue_panel`: blocked items (incl. feeding amounts)
  - `needs_more_evidence_panel`: items needing more evidence
- `chain_steps`: 5-step auto-healing chain (all simulated)
- `aggregate_summary`: counts; `safe_to_publish_count` always 0
- `operator_summary`:
  - `one_click_triggers_full_chain`: true
  - `per_item_review_required`: false
  - `no_publish_performed`: true
  - `no_db_write_performed`: true
- `operator_attention_items`: highlights feeding amount rejections
- `html_preview`: backend-embeddable HTML snippet
- `forbidden_operator_actions`: list of disallowed actions

### Per-row healing_steps

Each row carries the `healing_steps` trace from Task 9:

```json
{
  "gate_check": {"publish_gate_status": "...", "simulated": true},
  "evidence_diagnosis": {...},
  "repair_plan": {...},
  "publish_gate_recheck": {...},
  "routing": {"next_queue_action": "..."}
}
```

## UI Behavior

- Operator sees the full auto-healing chain (5 steps) in the HTML.
- Three panels show routing results; counts match Task 9 chain output.
- Product 54 feeding amount appears in exception panel and attention items.
- `data-publish-allowed="false"` and `data-safe-to-publish="false"` on every row.
- No "authorize publish" button; no per-item manual review required.
- Forbidden actions list explicitly excludes `authorize_item_publish`, `publish_to_ozon`, etc.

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

No DB connection, no SQL, no local DB write, no exception queue write, no Ozon
write, no publish, no AI/OCR/Vision call.

## Verification

- Task 10 tests: **23/23 passed**
- Task 7/8/9/10 chain regression: **159/159 passed**
  - `test_run_listing_click_automation_chain_dry_run.py`
  - `test_build_operator_acceptance_review_dry_run.py`
  - `test_build_operator_acceptance_review_ui_dry_run.py`
  - `test_orchestrate_publish_gate_recheck_after_trusted_fact_apply_dry_run.py`
  - `test_run_one_click_listing_auto_healing_dry_run.py`
  - `test_build_one_click_listing_ui_dry_run.py`

## Next Phase

Still NOT real DB writes and NOT Ozon publish. Optional next step: wire the
UI surface into a FastAPI route or Jinja2 template for operator walkthrough
(remains dry-run). Real operations still require explicit human authorization.
