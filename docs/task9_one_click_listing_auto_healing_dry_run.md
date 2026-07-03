# Task 9 — One-Click Listing Auto-Healing (Dry-Run)

- status: COMPLETE (dry-run only)
- generated_at: 2026-06-26
- safety: `safe_to_publish=false`, no DB / SQL / Ozon / AI / OCR

## Goal

Operator clicks **"上架" once**. The system itself runs the full auto-healing
chain. The operator is NOT required to review each item (e.g. Product 54).

```
gate check -> evidence diagnosis -> repair plan -> recheck -> routing
```

## Scope Extension (Direction C)

OCR text-layer is scoped as the extension of the exception queue repair chain's
"weight / feeding-amount text-evidence extraction and auto-diagnosis" layer. It
does NOT open a new full 1688 collection branch. The diagnosis layer reuses
`tools/enrich_listing_exception_queue_with_weight_diagnosis.py`.

## Implemented

- `tools/run_one_click_listing_auto_healing_dry_run.py`
- `tests/test_run_one_click_listing_auto_healing_dry_run.py`
- `docs/task9_one_click_listing_auto_healing_dry_run.md` (this file)

## Contract

- `chain_name`: `one_click_listing_auto_healing_dry_run`
- `mode`: `one_click_listing_auto_healing_dry_run`
- `trigger`: `one_click_listing`
- `chain_steps` (5, all `simulated`):
  1. `gate_check` — infer publish_gate_status from blockers
  2. `evidence_diagnosis` — weight diagnosis (feeding_amount / trusted_weight / minimal)
  3. `repair_plan` — repair preview + apply plan
  4. `publish_gate_recheck` — simulated recheck after repair plan
  5. `routing` — route to three previews

### Inputs

- `exception_queue_items`: raw exception queue items with blockers
- `weight_evidence_fixtures`: per-product evidence, keyed by product_id
  - `diagnosis_type`: `feeding_amounts` | `trusted_weight` | `minimal`

### Outputs

- `publish_candidate_preview`: items that recheck to `publish_gate_ready`
- `exception_queue_preview`: items that stay blocked (incl. feeding amounts)
- `needs_more_evidence_preview`: items with no usable evidence
- `aggregate_summary`: counts; `safe_to_publish_count` always 0
- `operator_summary`:
  - `one_click_triggers_full_chain`: true
  - `per_item_review_required`: false
  - `no_publish_performed`: true
  - `no_db_write_performed`: true

### Per-item healing_steps

Each item carries a `healing_steps` trace:

```json
{
  "gate_check": {"publish_gate_status": "still_blocked", "simulated": true},
  "evidence_diagnosis": {"likely_missing_hop": "...", "can_auto_repair_preview": false, "simulated": true},
  "repair_plan": {"repair_preview_status": "...", "apply_plan_present": true, "simulated": true},
  "publish_gate_recheck": {"publish_gate_status": "...", "simulated": true},
  "routing": {"next_queue_action": "..."}
}
```

## Routing Rules (auto, no per-item review)

| diagnosis | recheck result | routing |
|-----------|----------------|---------|
| feeding amount (7g / 7克 / 7 г) | `still_blocked` | `exception_queue_preview` |
| trusted weight, repair_preview_available | `publish_gate_ready` | `publish_candidate_preview` |
| no evidence (minimal) | `needs_more_evidence` | `needs_more_evidence_preview` |
| no weight blocker | (pass-through) | `publish_candidate_preview` |

Feeding amounts NEVER enter `publish_candidate_preview`, even if a fixture
mistakenly marks them ready. `publish_gate_ready` is preview-only and does NOT
mean `safe_to_publish=true`.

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

- Task 9 tests: **32/32 passed**
- Task 7/8/9 chain regression: **136/136 passed**
  - `test_run_listing_click_automation_chain_dry_run.py`
  - `test_build_operator_acceptance_review_dry_run.py`
  - `test_build_operator_acceptance_review_ui_dry_run.py`
  - `test_orchestrate_publish_gate_recheck_after_trusted_fact_apply_dry_run.py`
  - `test_run_one_click_listing_auto_healing_dry_run.py`
- Full suite: 1998 passed; 10 pre-existing failures in unrelated modules
  (`collector_review_source_allowlist`, `operator_acceptance`,
  `ozon_price_band_scoring`, `real_test_operator_acceptance_export_ui`,
  `selection_manual_*`) — none depend on Task 9 code.

## Next Phase

Still NOT real DB writes and NOT Ozon publish. Optional next step: wire the
one-click trigger into a backend page / operator acceptance walkthrough
(remains dry-run). Real operations still require explicit human authorization.
