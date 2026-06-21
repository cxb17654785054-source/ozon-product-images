# Image Module V2 Contract Architecture

## 1. Background

### Problem Statement
Product 38 Ozon image API integration was successful:
- `v1/product/pictures/import` API call succeeded
- 4 images imported with `state=imported`
- `product_38_main.jpg` marked as `is_primary=true`

However, **Seller UI visual inspection confirmed the image assets quality failed**:
- The issue is not the Ozon API
- The issue is the **image strategy and image asset quality**
- Current images do not meet Ozon marketplace standards for click-through and conversion

### User-Confirmed Strategy
After discussion with the user, the following strategy was confirmed:

1. **Main Image**: AI generation allowed, but cost is high, so only generate main image
2. **Detail Images**: Do NOT do full AI generation set
3. **Detail Images Source**: Use images collected from 1688
4. **Detail Images Processing**: Only do Chinese text removal → Russian translation → Russian text relayout → localization
5. **Future Optimization**: After product has traffic/sales, consider full image set deep optimization
6. **Hermes Free Generation**: NOT allowed (no uncontrolled image generation)
7. **Module Requirement**: Need an **image production module / e-commerce image group template**, not ad-hoc fixes to individual images

---

## 2. Current 10-Layer Contract Chain

The image module v2 contract chain has been implemented with 10 layers:

| Layer | Proposal Field | Status |
|-------|----------------|--------|
| 1. Strategy Layer | `image_strategy_v2_bundle` | ✓ Connected |
| 2. Router Layer | `image_execution_readiness_router` | ✓ Connected |
| 3. Pipeline Contracts Layer | `image_pipeline_contracts_v2_bundle` | ✓ Connected |
| 4. Adapter Contracts Layer | `image_adapter_contracts_v1` | ✓ Connected |
| 5. Dry-Run Simulation Layer | `image_adapter_dry_run_simulation_v1` | ✓ Connected |
| 6. Authorization Gate Layer | `image_real_execution_authorization_gate_v1` | ✓ Connected |
| 7. Authorization Request Package Layer | `image_real_execution_authorization_request_package_v1` | ✓ Connected |
| 8. Production Module Layer | `image_production_module_v1` | ✓ Connected |
| 9. Task Plan Layer | `image_production_task_plan_v1` | ✓ Connected |
| 10. Quality Evidence Bridge Layer | `image_quality_evidence_bridge_v1` | ✓ Connected |

All layers are **contract-only**, **record-only**, and **execution_allowed=False**.

---

## 3. Layer Responsibilities

| Layer | Function | Source File | Purpose | Execution Allowed | In Proposal |
|-------|----------|-------------|---------|-------------------|-------------|
| **Strategy** | `build_image_strategy_v2_bundle()` | `commerce_image_strategy.py` | Define overall image strategy, cost gate, quality gate | No | Yes |
| **Router** | `build_image_execution_readiness_router()` | `commerce_image_strategy.py` | Route between contract-only and real execution paths | No | Yes |
| **Pipeline Contracts** | `build_image_pipeline_contracts_v2_bundle()` | `commerce_image_strategy.py` | Define main image generator + detail localization pipeline contracts | No | Yes |
| **Adapter Contracts** | `build_image_adapter_contracts_v1()` | `commerce_image_strategy.py` | Define OCR, translation, inpainting, render, export, main generation adapter contracts | No | Yes |
| **Dry-Run Simulation** | `build_image_adapter_dry_run_simulation_v1()` | `commerce_image_strategy.py` | Simulate adapter chain execution with fake/simulated evidence | No | Yes |
| **Authorization Gate** | `build_image_real_execution_authorization_gate_v1()` | `commerce_image_strategy.py` | Define authorization requirements for real execution | No | Yes |
| **Authorization Request Package** | `build_image_real_execution_authorization_request_package_v1()` | `commerce_image_strategy.py` | Package authorization request for user review | No | Yes |
| **Production Module** | `build_image_production_module_v1()` | `image_production_module.py` | Unified production module with image group template, input/output manifest | No | Yes |
| **Task Plan** | `build_image_production_task_plan_v1()` | `image_production_tasks.py` | Break down into main image task + detail localization tasks | No | Yes |
| **Quality Evidence Bridge** | `build_image_quality_evidence_bridge_v1()` | `image_quality_evidence_bridge.py` | Bridge task outputs to quality gates, define reimport readiness | No | Yes |

### Key Design Points

- **All layers are contract-only**: No real execution, no provider calls, no image operations
- **All layers enforce `execution_allowed=False`**: Safety boundary is explicit in each function
- **Fake/simulated evidence cannot pass quality gates**: Evidence must be marked as real quality evidence
- **Even with real evidence ready, reimport requires separate authorization**: No automatic reimport permission

---

## 4. Current Safety Boundaries

All contract functions enforce these safety boundaries:

| Boundary | Status |
|----------|--------|
| Read real images | ❌ Blocked |
| OCR provider calls | ❌ Blocked |
| Vision provider calls | ❌ Blocked |
| Image generation provider calls | ❌ Blocked |
| Translation provider calls | ❌ Blocked |
| Export JPEG/PNG | ❌ Blocked |
| Reimport Ozon images | ❌ Blocked |
| Write to database | ❌ Blocked |
| External collection | ❌ Blocked |
| **Simulated/fake evidence → reimport** | ❌ Blocked |
| **Real evidence ready → automatic reimport** | ❌ Blocked (requires separate authorization) |

### Authorization Philosophy

The authorization system follows these principles:

1. **Separate authorization per action**: Each action (read images, OCR, translation, inpainting, generation, export, reimport) requires its own authorization token
2. **No blanket authorization**: User cannot approve "all at once"
3. **Staged authorization sequence**: 
   - Stage 1: Read real images (low risk)
   - Stage 2: Detail localization processing (medium risk)
   - Stage 3: Main image generation (high risk, paid)
   - Stage 4: Mark real quality evidence (high risk)
   - Stage 5: Ozon reimport (highest risk)
4. **Quality evidence must be explicitly marked as real**: Simulated/fake evidence never passes quality gates
5. **Reimport always requires separate authorization**: Even after quality evidence is ready, reimport needs explicit user approval

---

## 5. Product 38 Proposal Image Fields

The Product 38 AI decision proposal (`tools/build_product_38_ai_decision_proposal.py`) contains the following image-related fields:

### Core Strategy Fields
| Field | Description |
|-------|-------------|
| `image_strategy_v2_bundle` | Overall image strategy bundle with cost gate, quality gate, production plan |
| `image_execution_readiness_router` | Routes between contract-only and real execution paths |
| `image_quality_gate_contract_v1` | Defines quality gate requirements |
| `image_quality_evidence_validation_v1` | Validates quality evidence against gate |

### Pipeline Contract Fields
| Field | Description |
|-------|-------------|
| `image_pipeline_contracts_v2_bundle` | Aggregates main image + detail localization pipeline contracts |
| `main_image_generator_v2_contract` | Contract for AI-generated main image |
| `localized_detail_image_pipeline_v2_contract` | Contract for 1688 detail image localization |

### Adapter Contract Fields
| Field | Description |
|-------|-------------|
| `image_adapter_contracts_v1` | All adapter contracts (OCR, translation, inpainting, render, export, main generation) |
| `image_adapter_dry_run_simulation_v1` | Simulated execution of adapter chain with fake evidence |

### Authorization Fields
| Field | Description |
|-------|-------------|
| `image_real_execution_authorization_gate_v1` | Authorization gate with per-action authorization matrix |
| `image_real_execution_authorization_request_package_v1` | Authorization request package for user review, includes token catalog |

### Production Module Fields
| Field | Description |
|-------|-------------|
| `image_production_module_v1` | Unified production module with image group template, input/output manifest schema |
| `image_production_task_plan_v1` | Task breakdown: main image AI task + 3 detail localization tasks |
| `image_quality_evidence_bridge_v1` | Bridge between task outputs and quality gates |

### Legacy Fields (Still Present)
| Field | Description |
|-------|-------------|
| `image_localization_plan` | Older localization plan (image_localization.py) |
| `ozon_main_image_generation_plan` | Older main image plan (main_image_generator.py) |
| `image_execution_readiness_gate` | Older readiness gate |
| `image_execution_plan_v2` | Older execution plan |
| Various mock adapter contracts | Legacy mock contract structures |

---

## 6. Checklist Before Real Execution

Before any real image execution can happen, the following checklist must be completed:

### Authorization Checklist

| Step | Action | Authorization Token Required | Risk Level |
|------|--------|------------------------------|------------|
| 1 | Read Product 38 existing image assets | `AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ` | Low |
| 2 | OCR text detection on 1688 detail images | `AUTHORIZE_PRODUCT_38_OCR_TEXT_DETECTION` | Medium |
| 3 | Translation (Chinese → Russian) | `AUTHORIZE_PRODUCT_38_TRANSLATION_PROVIDER` | Medium |
| 4 | Text removal / inpainting | `AUTHORIZE_PRODUCT_38_TEXT_REMOVAL_INPAINTING` | Medium |
| 5 | Russian text relayout render + export | `AUTHORIZE_PRODUCT_38_RENDER_EXPORT` | Medium |
| 6 | Main image AI generation | `AUTHORIZE_PRODUCT_38_MAIN_IMAGE_GENERATION` | High (Paid) |
| 7 | Mark quality evidence as real | `AUTHORIZE_PRODUCT_38_MARK_REAL_QUALITY_EVIDENCE` | High |
| 8 | Ozon image reimport | `AUTHORIZE_PRODUCT_38_OZON_IMAGE_REIMPORT` | Highest |

### Authorization Principles

1. **Each step requires explicit user approval**: No automatic progression
2. **Tokens are action-specific**: One token does not grant permission for other actions
3. **Staged progression**: Complete earlier stages before requesting later ones
4. **Evidence inspection**: User should review outputs before marking as real quality evidence
5. **Reimport is final gate**: Only after all other steps complete and evidence passes quality gate

### What Cannot Happen Without Authorization

- Reading any real image files from disk
- Calling any OCR/vision/translation/image generation providers
- Exporting any JPEG/PNG files
- Uploading any images to Ozon
- Writing any quality evidence to database
- Executing any part of the image pipeline

---

## 7. Recommendations

### Immediate Recommendation: Stop Adding New Contracts

The current 10-layer contract chain is **sufficient for planning and authorization purposes**:

- Strategy is defined
- Pipelines are contracted
- Tasks are planned
- Authorization flow is documented
- Quality evidence bridge is implemented

**Do not add more contract layers without actual execution need.**

### Next Steps (When User Authorizes)

1. **Wait for user authorization**: User must explicitly approve specific actions
2. **Minimal trial run**: If user authorizes Stage 1 (read images), implement minimal read-only inspection
3. **Incremental progression**: Only implement later stages after earlier stages are complete and reviewed
4. **No speculative implementation**: Do not implement execution code without authorization

### Current State: Record-Only / Planning-Only

Without user authorization:
- Stay in **record-only mode**
- Stay in **planning-only mode**
- All outputs are contracts, not executable code
- All evidence is simulated, not real
- No images are generated or modified
- No images are uploaded to Ozon

---

## 8. Commits Summary

| Commit | Description |
|--------|-------------|
| `397b7e7` | feat: add image production module v1 contract |
| `3ce9ce4` | feat: surface image production module in product 38 proposal |
| `e8d7b2e` | feat: add image production task contracts |
| `ad9e100` | feat: surface image production task plan in product 38 proposal |
| `b943bca` | feat: add image quality evidence bridge contract |
| `c5b34d6` | feat: surface image quality evidence bridge in product 38 proposal |

---

## 9. Related Files

### Core Service Files
| File | Description |
|------|-------------|
| `app/services/commerce_image_strategy.py` | Main image strategy contract functions (18+ functions) |
| `app/services/image_production_module.py` | Production module with image group template |
| `app/services/image_production_tasks.py` | Task breakdown contracts |
| `app/services/image_quality_evidence_bridge.py` | Quality evidence bridge |
| `app/services/image_tool_adapters.py` | Adapter contracts and execution plans |
| `app/services/image_localization.py` | Localization plan functions |
| `app/services/main_image_generator.py` | Main image template functions |
| `app/services/collection_image_evidence.py` | Image evidence collection (has real file reading) |

### Test Files
| File | Description |
|------|-------------|
| `tests/test_commerce_image_strategy.py` | 56 tests for strategy contracts |
| `tests/test_image_production_module.py` | 20 tests for production module |
| `tests/test_image_production_tasks.py` | 31 tests for task contracts |
| `tests/test_image_quality_evidence_bridge.py` | 22 tests for evidence bridge |
| `tests/test_build_product_38_ai_decision_proposal.py` | 111 tests for proposal integration |

---

## 10. Conclusion

The image module v2 contract architecture provides a complete planning and authorization framework for Product 38 image optimization. All contracts are record-only, execution is blocked, and authorization requires explicit user approval at each stage.

**The next action depends entirely on user authorization. Without authorization, the system stays in planning-only mode.**