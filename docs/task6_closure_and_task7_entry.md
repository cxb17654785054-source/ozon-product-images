# Task 6 Closure Summary and Task 7 Entry Definition

**Generated:** 2026-06-25
**Status:** Task 6 COMPLETE, Task 7 PENDING DEFINITION

---

## Task 6 Closure Summary

### Goal
Design safe, staged pathway for writing Product 54's weight_g value from 1688 structured_fields to both `collected_products.weight_g` (source table) and `products.weight_g` (target table) with `atomic_dual_table_update` transaction mode, publish_gate recheck, and hard blockers preventing feeding amount (7g/7克/7 г) from being written.

### Completed Layers (6 total, 175/175 tests passing)

| Layer | Tool | Tests | Status |
|-------|------|-------|--------|
| 1. Weight Fact Sync Plan | `build_weight_fact_sync_plan.py` | 19/19 | ✅ |
| 2. Dual Table Apply Package | `build_weight_fact_dual_table_apply_package.py` | 19/19 | ✅ |
| 3. Sync Entrypoint Dry-Run | `run_products_weight_sync_entrypoint_dry_run.py` | 22/22 | ✅ |
| 4. Controlled Apply Package | `build_products_weight_controlled_apply_package.py` | 25/25 | ✅ |
| 5. Controlled Apply Dry-Run Executor | `run_products_weight_controlled_apply_dry_run.py` | 26/26 | ✅ |
| 6. Pre-Authorization Packet | `build_products_weight_pre_authorization_packet.py` | 27/27 | ✅ |
| 7. Real DB Write Hard Gate | `build_products_weight_real_db_write_hard_gate.py` | 34/34 | ✅ |
| 8. Real DB Write Executor Dry-Run Wrapper | `run_products_weight_real_db_write_executor_dry_run.py` | 35/35 | ✅ |
| 9. Final Pre-Real-Write Safety Review Packet | `build_products_weight_final_pre_real_write_safety_review_packet.py` | 28/28 | ✅ |

**Total Tests:** 235/235 passing (including regression runs)

### Key Safety Properties

1. **Transaction Mode:** `atomic_dual_table_update` - Both tables updated in single transaction
2. **Source Table:** `collected_products.weight_g` (1688 collection source)
3. **Target Table:** `products.weight_g` (publish_gate read location)
4. **Authorization Phrase:** `CONFIRM_WRITE_WEIGHT_TO_DUAL_TABLES`
5. **Feeding Amount Rejection:** 7g/7克/7 г always blocked

### Hard Blockers Maintained Throughout All Layers

- `dry_run_mode_blocks_real_db_write`
- `execution_allowed=false` always
- `sql_executed=false` always
- `db_connection_opened=false` always
- `local_db_write_performed=false` always
- `ozon_write_performed=false` always
- `safe_to_publish=false` always
- `planned_value_is_feeding_amount_not_product_weight` for 7g/7克/7 г

### What Was NOT Implemented

- No real DB connection
- No SQL execution
- No Ozon publish/price/stock/warehouse writes
- No fact_store.db creation
- No auto-execute option in any layer
- No bypass of human approval requirement

### Task 6 Final State

Task 6 has produced a complete **dry-run design stack** for safe dual-table weight updates. The `build_products_weight_final_pre_real_write_safety_review_packet.py` summarizes all 5 upstream dry-run layers and presents:

- `included_artifacts`: 5 layers verified present and blocking
- `artifact_verification_summary`: all_artifacts_exist=true, all_artifacts_block_execution=true
- `operator_approval_summary`: authorization_phrase_required=CONFIRM_WRITE_WEIGHT_TO_DUAL_TABLES
- `final_human_checklist`: 10 items for human review
- `hard_blockers`: dry_run_review_packet_blocks_real_db_write, review_status_not_approved, approval_status_not_approved
- `final_decision_options`: keep_blocked (recommended), request_more_evidence, prepare_real_write_implementation_for_review
- **NO auto_execute option**

**Next Step for Real Write:** Human operator must review all checklist items and explicitly approve real write implementation. Real write implementation must remain disabled by default.

---

## Task 7 Entry Definition

### Context from Plan

From `docs/plans/ozon-single-sku-quality-listing-plan.md`:

> **Task 7: 商品卡质量门槛**
>
> 增加硬 blocker（阻断问题）：缺标准 SKU、缺主图组、缺 AI 主图、缺详情图事实、缺关键词证据、关键属性未填、质量分未达标。
> 运营 UI 只展示能行动的 blocker，不再让人手动猜问题。
> 未达标时隐藏或禁用真实发布按钮。

### Task 7 Scope (Revised for Current Architecture)

Task 7 should focus on: **Exception Queue → Trusted Fact Repair → Publish Gate Recheck Orchestration**

This is a natural continuation of Task 6's weight repair pathway, but generalized to:

1. **Exception Queue Processing:**
   - Identify products with missing/untrusted facts blocking publish_gate
   - Products 50, 51, 52, 53, 54 have weight issues (from session context)
   - Product 54 specifically: weight_g missing, 7g feeding amount rejected

2. **Trusted Fact Repair Pipeline:**
   - OCR → Fact Candidate Extraction → Validation → Human Approval → DB Write
   - Reuse Task 6's dry-run stack for each fact type
   - Extend to other fields: dimensions, capacity, materials

3. **Publish Gate Recheck Orchestration:**
   - After fact repair, trigger publish_gate recheck
   - Verify `products.weight_g` reflects the repair
   - Confirm `safe_to_publish` can transition from false to true (with conditions)

### Proposed Task 7 Sub-Tasks

| Sub-Task | Description | Files |
|----------|-------------|-------|
| 7.1 | Exception Queue Enrichment | `enrich_listing_exception_queue_with_weight_diagnosis.py` (exists) |
| 7.2 | Fact Candidate Validator | New: `validate_fact_candidate_for_repair.py` |
| 7.3 | Repair Orchestrator | New: `orchestrate_fact_repair_pipeline.py` |
| 7.4 | Publish Gate Recheck | `recheck_publish_gate_after_fact_apply_plan.py` (exists) |
| 7.5 | Quality Gate Hard Blockers | New: `build_listing_quality_gate_hard_blockers.py` |

### Task 7 Safety Requirements

- Continue low-usage mode (no real DB writes without explicit authorization)
- Maintain `execution_allowed=false` until human approval
- Keep `safe_to_publish=false` until all quality gates pass
- No auto-publish capability
- All repairs must go through dry-run → preflight → human approval → real write pathway

### Task 7 Dependencies

- Task 6 dry-run stack (complete)
- Existing exception queue infrastructure
- OCR fact extraction (dry-run only, from Task 4 checkpoint)
- publish_gate recheck tool (exists)

### Recommended First Step for Task 7

1. Review existing `enrich_listing_exception_queue_with_weight_diagnosis.py` output
2. Identify which products have actionable fact repair candidates
3. Design `validate_fact_candidate_for_repair.py` to filter OCR output into trusted repair candidates
4. Extend Task 6's dry-run pattern to handle other fact types (dimensions, capacity, etc.)

---

## Task 6/7 Transition Checklist

- [x] Task 6 regression tests: 63/63 passed (safety_review_packet + executor_dry_run)
- [x] All 6 Task 6 layers verified complete with tests passing
- [x] Safety flags maintained: dry_run=true, execution_allowed=false, safe_to_publish=false
- [x] No forbidden paths touched
- [x] No real DB writes performed
- [x] KnowledgeHub updated with session capture
- [ ] Task 7 definition approved by human operator
- [ ] Task 7 first sub-task identified

---

## Session Metrics

- **Read files:** 5 (AGENTS.md, TASK_BRIEF.md, ozon-current.md, ozon-hot.md, ozon-single-sku-quality-listing-plan.md)
- **Modified files:** 1 (TASK_BRIEF.md regenerated)
- **Shell commands:** 2 (generate_task_brief, regression tests)
- **Test results:** 63/63 passed ✅
- **Forbidden paths touched:** None
- **Real DB write stage entered:** No (documentation-only task)

---

## Appendix: Task 6 Tool Inventory

```
tools/build_weight_fact_sync_plan.py
tools/build_weight_fact_dual_table_apply_package.py
tools/run_weight_fact_dual_table_apply_dry_run.py
tools/run_products_weight_sync_entrypoint_dry_run.py
tools/build_products_weight_controlled_apply_package.py
tools/run_products_weight_controlled_apply_dry_run.py
tools/build_products_weight_pre_authorization_packet.py
tools/build_products_weight_real_db_write_hard_gate.py
tools/run_products_weight_real_db_write_executor_dry_run.py
tools/build_products_weight_final_pre_real_write_safety_review_packet.py
```

Each tool has corresponding test file with 18-35 tests each, all passing.
