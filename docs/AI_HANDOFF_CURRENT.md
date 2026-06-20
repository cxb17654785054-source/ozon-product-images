# AI_HANDOFF_CURRENT.md - ozon-platform current handoff

Last updated: 2026-06-20

This file records only the current handoff state. Historical decisions and detailed background should be checked through LLM Wiki / KnowledgeHub when needed.

## Product 38 Russian Image Execution Prep (2026-06-20)

- Sprint: `Product 38 Russian Image Execution Prep Sprint`.
- Product 38 card exists: `offer_id=PLATFORM-38`, `ozon_product_id=5178756010`, `import_status=imported`, `card_exists=true`, `price=735.00`, `description_category_id=17028673`, `type_id=95189`.
- Image execution prep is complete as a record-only framework. New artifacts:
  - `data/operator_acceptance/product_38_image_execution_prep.md`
  - `data/operator_acceptance/product_38_image_delivery_manifest_template.json`
  - `data/operator_acceptance/product_38_public_image_url_manifest_template.json`
  - `data/operator_acceptance/product_38_image_acceptance_rules.json`
  - `data/operator_acceptance/product_38_image_payload_update_plan.json`
- Waiting for Russian JPEG/PNG public direct image URLs.
- Future payload update is image fields only: `primary_image`, `images`.
- Future confirmation token: `UPDATE_IMAGES:PLATFORM-38:5178756010`.
- No stock update: stock endpoint remains untouched and `stock_quantity_set=0`.
- Safety boundary preserved: no Ozon API call, no `/v3/product/import`, no `/v1/product/import/info`, no `/v3/product/info/list`, no image body read/download, no OCR/vision/provider, no image generation/upload, no daily workflow, and no auto listing.
- Next route: Russian JPEG/PNG image production outside this sprint, then `Product 38 Image URL Payload Update Sprint` after public direct URLs are available.

## Product 38 Official Image Defects (2026-06-20)

- Sprint: `Product 38 Official Image Defects Record Sprint`.
- Product 38 card exists: `offer_id=PLATFORM-38`, `ozon_product_id=5178756010`, `import_status=imported`, `card_exists=true`, `price=735.00`, `description_category_id=17028673`, `type_id=95189`.
- Ozon official backend defects confirm image replacement is required.
- Official defects: primary image download failed and Ozon used the first additional image instead; unsupported image format and images must be converted to JPEG or PNG; photo links cannot be downloaded and must be replaced with direct image links.
- Updated artifacts: `data/operator_acceptance/product_38_image_replacement_plan.json` and `data/operator_acceptance/product_38_russian_image_asset_build_package.json`.
- Next step is not reimport yet. Continue with `Product 38 Russian Image Execution / Public JPEG-PNG URL Sprint` to prepare rebuilt main image plus additional public direct JPEG/PNG URLs.
- Stock remains untouched: no stock endpoint, no warehouse write, no stock mutation, `stock_quantity_set=0`.
- Safety boundary preserved: no Ozon API call, no `/v3/product/import`, no `/v1/product/import/info`, no `/v3/product/info/list`, no image body read/download, no OCR/vision/provider, no image generation, no daily workflow, and no auto listing.

## Product 38 Image Replacement Plan (2026-06-20)

- Sprint: `Product 38 Image Replacement Plan Sprint`.
- Product 38 card exists in the new Ozon store: `offer_id=PLATFORM-38`, `ozon_product_id=5178756010`, `import_status=imported`, `card_exists=true`, `price=735.00`, `description_category_id=17028673`, `type_id=95189`.
- Current image state is `NOT_PUBLISH_QUALITY`.
- User-confirmed root causes are fixed for planning purposes: image size is not Ozon-ready, images are not translated to Russian, and the layout was not rebuilt for Ozon.
- Existing image warnings remain: `primary_image_load_failed`, `pics_wrong_content_type`, and `some_image_failed`.
- Replacement plan artifact: `data/operator_acceptance/product_38_image_replacement_plan.json`.
- Next step is not another URL/content-type audit and not an immediate reimport. Continue with `Product 38 Russian Image Asset Build Sprint` to prepare Russian-localized, Ozon-size-ready public image URLs, then later run one controlled image-field reimport.
- Future payload fields to replace: `primary_image`, `images`.
- Stock remains untouched: no stock endpoint, no warehouse write, no stock mutation, `stock_quantity_set=0`.
- Safety boundary preserved: no Ozon API call, no `/v3/product/import`, no `/v1/product/import/info`, no `/v3/product/info/list`, no image body read/download, no OCR/vision/provider, no daily workflow, and no auto listing.

## Product 38 Created Card Verification (2026-06-20)

- Sprint: `Product 38 Created Card Verification Sprint`.
- Product 38 is present in the new Ozon store: single `v3/product/info/list` query for `product_id=5178756010` returned `card_exists=true`, `offer_id=PLATFORM-38`, `description_category_id=17028673`, `type_id=95189`, `price=735.00`, `rate_limited=false`.
- Result artifact: `data/operator_acceptance/product_38_ozon_created_card_verification.json`.
- The query did not repeat `/v3/product/import` and did not call `/v1/product/import/info`.
- Ozon still reports image warnings only: `primary_image_load_failed`, `pics_wrong_content_type` (twice), and `some_image_failed`. `validation_errors=[]` after classifying `ERROR_LEVEL_WARNING` as warnings.
- Visibility/moderation fields were not conclusively extracted from this first summary (`visible=false`, `status=null`, `moderation_status=null` in the artifact); next sprint should improve status extraction or run a single follow-up after waiting if needed.
- Stock safety: no stock endpoint, no warehouse write, no stock mutation, `stock_quantity_set=0`.

## Product 38 New Store Import Attempt (2026-06-20)

- Sprint: `Product 38 New Store Single Limit Probe and Controlled Import Sprint`.
- Runtime credential check passed for the new store: `client_id=5089931`, `api_key_masked=511b...b01f`, `base_url_host=api-seller.ozon.ru`; old key masks `bf9f...6a49` and `b6b4...d580` are not active.
- Single `/v4/product/info/limit` probe succeeded without rate limit: `rate_limited=false`, `operation_limits=[{"limit":30000,"limit_type":"RATE_LIMIT_PER_MINUTE"}]`, `errors=[]`, `warnings=["response_status_unavailable_from_client"]`.
- Single Product 38 `/v3/product/import` was submitted for `run_id=LP-38-20260620040821`, `offer_id=PLATFORM-38`, payload `data/listing_preflight/LP-38-20260620040821/payload.json`.
- Ozon returned `task_id=4879450823`; do not query `/v1/product/import/info` until the next sprint.
- Stock safety: no stock endpoint, no warehouse write, no stock mutation, `stock_quantity_set=0`.

Latest strategic roadmap: `docs/OZON_SEMI_AUTO_LISTING_AND_OPERATIONS_ROADMAP.md`. Phase 1 is semi-automatic safe listing, not proving in advance that a product will sell; market evidence is soft evidence by default.

---

## 图片模块战略方向（2026-06-18）

Product 38 已进入 guarded dry-run / operator review export 阶段，但图片模块需要升级。

### Image Localization（图片本土化模块）v1

**目标**：把 1688 中文商品图处理成适合 Ozon 的俄文化商品图。

**功能边界**：
- 图片类型分流：主图候选、详情图、尺寸图、参数图、包装图；
- 检测中文/CJK；
- OCR 提取图中文字；
- 中文文案翻译/改写成俄文；
- 擦除原中文文字；
- 重新渲染俄文文本；
- 检查是否仍残留 CJK、俄文是否溢出、文字是否可读。

**可借鉴方案**：
- PaddleOCR（OCR/text detection）；
- DeepL 或同类翻译 API（文本翻译与术语表）；
- Canva image translator / Adobe Express Translate（产品形态借鉴）；
- IOPaint/lama-cleaner（擦字、inpainting/outpainting）。

### Ozon Main Image Generator（Ozon 主图生成模块）v1

**目标**：每个商品生成一张更适合 Ozon 点击率的主图。

**功能边界**：
- 从已选图片中选择主图候选；
- 商品主体抠图；
- 背景清理/白底化/轻场景化；
- 套用 Ozon 类目主图模板；
- 添加俄文卖点标签；
- 导出 `main_image_v1.png` 和 `main_image_meta.json`；
- 保持商品主体真实，不生成虚假细节。

**可借鉴方案**：
- rembg（背景移除）；
- Canva / Adobe Express（电商图模板和设计工作流）；
- IOPaint/lama-cleaner（局部修补、扩图、擦除干扰元素）。

### 实施顺序

1. 第一阶段：文档和接口设计，不执行真实 OCR/vision/AI/provider；
2. 第二阶段：image localization v1 本地接口（输入图片路径/metadata，输出 localization plan，不真实处理图片，record-only）；
3. 第三阶段：main image generator v1 模板规划（输入商品图、标题、卖点、类目，输出 main image generation plan，不真实生成图片，record-only）；
4. 第四阶段：用户明确授权后，接入实际 OCR/translation/inpainting/background removal 工具。

### 图片模块安全边界

- 未经用户明确授权，不调用 OCR；
- 未经用户明确授权，不调用 vision；
- 未经用户明确授权，不调用 AI/provider；
- 未经用户明确授权，不调用外部 API；
- 不读取 `.env`、tokens、cookies、browser profile、`chrome_cdp_profile`、localStorage；
- 不写 DB；
- 不发布 Ozon；
- 不上传图片到 Ozon；
- 不批量处理真实商品图片；
- 不做全项目大审计。

### GOAL-IMAGE-MVP 阶段边界（2026-06-19）

Commit `98d851e feat: add goal image mvp phase boundary report` 已落地 `goal_image_mvp_phase_boundary_report_v1`。

当前状态：
- schema / planning / preflight / passthrough 阶段已完成；
- 当前状态是 `SCHEMA_READY_EXECUTION_BLOCKED`；
- `real_adapter_implementation` 仍是 `AUTHORIZATION_REQUIRED`；
- 这不表示真实 adapter 已完成，也不表示可执行。

强制保持 false：
- `execution_allowed=False`；
- `real_execution_allowed=False`；
- `implementation_allowed=False`；
- `human_intervention_required=False`。

下一阶段是 `real_adapter_implementation_phase`，进入前需要用户明确授权；任何真实 provider/image execution 之前还需要第二道安全 gate。

Daily workflow 只 passthrough/sanitize Product 38 proposal 中的 `goal_image_mvp_phase_boundary_report`，不 recompute、不运行 real preflight、不读/处理真实图片、不调用 OCR/vision/provider/API、不写 DB、不执行 Ozon 操作。

### Mock Adapter Validation Report（2026-06-19）

Commit `8d65af5 feat: surface mock adapter validation in product 38 proposal` 已将 `mock_image_adapter_validation_report` 接入 Product 38 proposal。

字段：
- `proposal["mock_image_adapter_validation_report"]`，来自 `build_mock_image_adapter_validation_report()`

Contract-only readiness field：
- `validated_adapter_count=6`
- `failed_adapter_count=0`
- `failed_adapters=[]`
- `ready_for_mock_adapter_validation=True`
- `ready_for_real_execution=False`

False 语义保持：
- `execution_allowed=False`
- `real_execution_allowed=False`
- `provider_execution_allowed=False`
- `image_file_read_allowed=False`
- `human_intervention_required=False`

Daily workflow 仍未接入；若接入，只能 passthrough + sanitize，不能 recompute、不能放行。

真实 adapter implementation 未开始；需要明确授权 + 第二道安全 gate 才能进入。

禁止：
- 真实图片读取/处理/生成
- OCR / vision / AI / provider / 外部 API
- DB 读写
- Ozon/API 写操作

### Mock Adapter Validation Daily Integration（2026-06-19）

Daily workflow 已接入 Product 38 proposal 中的 `mock_image_adapter_validation_report`，来源是 proposal passthrough，不在 daily 内重算 builder。

新增字段路径：
- `readiness_overview["mock_image_adapter_validation_report"]`
- `report["summary"]["mock_image_adapter_validation_report"]`
- `report["mock_image_adapter_validation_report"]`
- `candidate_queue["candidate_queue"][0]["mock_image_adapter_validation_report"]`

Daily sanitize 强制保持 false：
- `execution_allowed=False`
- `real_execution_allowed=False`
- `provider_execution_allowed=False`
- `image_file_read_allowed=False`
- `human_intervention_required=False`
- `validation_summary["ready_for_real_execution"]=False`

允许保留 mock readiness：
- `ready_for_mock_adapter_validation=True`
- `validated_adapter_count=6`
- `failed_adapter_count=0`
- `failed_adapters=[]`

真实 adapter implementation 未开始；real image execution 仍禁止。

本 sprint 未触碰真实图片 / OCR / vision / provider / DB / Ozon/API；未新增常规人工 review 主流程。

### Mock Adapter Contract Readiness Closure（2026-06-19）

新增 mock adapter contract chain 收口 report：contract chain closed、mock validation 通过、daily passthrough 完成；real adapter implementation 仍未授权、real image execution 仍禁止。

新增字段：
- `proposal["mock_adapter_contract_readiness_closure_report"]`，来自 `build_mock_adapter_contract_readiness_closure_report(...)`

Daily passthrough 路径（来源 proposal，不重算）：
- `readiness_overview["mock_adapter_contract_readiness_closure_report"]`
- `report["summary"]["mock_adapter_contract_readiness_closure_report"]`
- `report["mock_adapter_contract_readiness_closure_report"]`
- `candidate_queue["candidate_queue"][0]["mock_adapter_contract_readiness_closure_report"]`

State：
- `contract_chain_complete=True`
- `mock_validation_complete=True`
- `daily_passthrough_complete=True`
- `ready_for_mock_adapter_validation=True`
- `ready_for_real_adapter_implementation=False`
- `ready_for_real_execution=False`

Daily sanitize 强制 false：
- `execution_allowed=False`
- `real_execution_allowed=False`
- `provider_execution_allowed=False`
- `image_file_read_allowed=False`
- `human_intervention_required=False`
- `real_adapter_implementation_allowed=False`

Real adapter implementation 未开始；real image execution 禁止；未触碰真实图片 / OCR / vision / provider / DB / Ozon/API；未新增常规人工 review 主流程。

### Real Adapter Implementation Authorization Plan（2026-06-19）

新增纯 planning-only 授权规划 report：明确 real adapter implementation 未授权、real image execution 禁止、未来实现需要哪些单独授权。

新增字段：
- `proposal["real_adapter_implementation_authorization_plan"]`，来自 `build_real_adapter_implementation_authorization_plan(...)`

Daily passthrough 路径（来源 proposal，不重算）：
- `readiness_overview["real_adapter_implementation_authorization_plan"]`
- `report["summary"]["real_adapter_implementation_authorization_plan"]`
- `report["real_adapter_implementation_authorization_plan"]`
- `candidate_queue["candidate_queue"][0]["real_adapter_implementation_authorization_plan"]`

State：
- `version=real_adapter_implementation_authorization_plan_v1`
- `status=REAL_ADAPTER_IMPLEMENTATION_NOT_AUTHORIZED`
- `mock_contract_chain_closed=True`
- `mock_validation_passed=True`
- `ready_for_real_adapter_implementation_planning=True`
- `ready_for_real_adapter_implementation=False`
- `ready_for_real_execution=False`

Daily sanitize 强制 false：
- `execution_allowed=False`
- `real_execution_allowed=False`
- `provider_execution_allowed=False`
- `image_file_read_allowed=False`
- `human_intervention_required=False`
- `real_adapter_implementation_allowed=False`
- `implementation_started=False`
- `real_adapter_code_created=False`

授权路径：
- `authorization_required_before_implementation` 包含：`real_adapter_implementation`、`image_file_read`、`provider_or_local_tool_selection`、`per_adapter_execution_scope`、`test_fixture_policy`、`rollback_policy`

adapter 候选：
- `background_removal`、`template_renderer`、`ocr`、`translation`、`inpainting`、`safety_validator`（均 `implementation_status=NOT_STARTED`、`implementation_allowed=False`、`execution_allowed=False`）

blocked_until_authorized：
- `real_image_file_read`、`real_image_processing`、`ocr_execution`、`vision_execution`、`provider_execution`、`external_api_execution`、`real_adapter_runtime_execution`

Real adapter implementation 未开始；real image execution 禁止；未触碰真实图片 / OCR / vision / provider / DB / Ozon/API；未新增常规人工 review 主流程。

---

## Product 38 当前定位

Product 38 latest commercial decision (2026-06-16): latest daily_ops is `data\daily_ops\PRODUCT-38-CODEX-20260616T1421Z`, latest preflight `run_id` is `LP-38-20260616141440`, and `blockers_count=7`. Market blockers have been downgraded to warnings / `market_risk`. Pricing review shows `sell_price_rub=0`, cost-plus suggested price about `1570-1613 RUB`, current `market_avg_price=300 RUB`, and `1613 RUB` is about `5.38x` the market average. Do not automatically write `sell_price_rub=1613`; pause Product 38 as a real priority sales SKU and keep it as `high_risk_listing` / preflight-daily chain test sample. Before any real sales attempt, recalibrate the market price band with identical or highly similar Ozon competitor samples.

Product 38 market evidence refresh plan is complete (2026-06-17): new local planning artifact is `data/product_38_market_evidence_refresh_plan.md`. The old `market_avg_price=300 RUB` is invalid/stale and must not be used for pricing because the keyword did not match Product 38, `price_samples=None`, category semantics did not match the slow-feeder bowl product, and the source is outdated. Correct Russian query candidates for the next refresh are `интерактивная кормушка для кошек и собак`, `миска для медленного кормления`, and `медленная кормушка для собак и кошек`. `sell_price_rub` remains `needs_human_decision`; do not auto-fill it from cost-plus or stale market average. The next step needs separate authorization for Ozon/CDP/Seller API read-only queries to generate fresh market evidence. Do not overwrite the old `operational_package.json`.

Product 38 approval decision input/template chain is closed through local record-only builders (2026-06-17): commit `436ef39 feat: validate product 38 approval decision input` added approval decision input schema v1 and `validate_approval_decision_input(payload, gate)` for validating future user `approve` / `reject` / `defer` inputs against the Product 38 approval gate. Commit `0896ae3 feat: build product 38 approval decision templates` added approval decision input template builder v1 and `build_approval_decision_input_template(gate, decision="defer")` for generating user-fillable approval JSON templates from `approval_items`. This layer is still record-only: even if a user submits `decision=approve`, the normalized decision/template must keep `safe_to_write_db=false`, `safe_to_publish=false`, `can_continue=false`, and `execution_allowed=false`. It must not write DB, execute decisions, connect to an executor, publish, change price, or change stock. Product 38 still must not reuse stale `market_avg_price=300`.

---

## Closed State

- Product 38 image selector manual review v1 is closed.
- `data/collection_images/38/manual_selection.json` is connected to listing preflight.
- `preflight_report.json` outputs `manual_image_selection_recognized=true`.
- `operational_package.json` contains the `manual_image_selection` summary.
- Product 38 local daily dry-run supports `--product-id 38`.
- `daily_ops_report.json` and `daily_ops_report.md` include Product 38 and `manual_image_selection` status.
- Product 38 daily report safety flags are all `false`.
- **Category candidate pack（类目候选包）小闭环已完成**（2026-06-17）。
  - 最新提交：`bfa8f8b fix: recall feeding category roots for candidate pack`
  - Product 38 真实 CLI：`py -3.14 tools\build_ozon_category_candidate_pack.py --product-id 38 --top-k 10 --offline`
  - roots 已包含：`[17028968, 17028673]`
  - rank 1：`17028673/95183 Автокормушка`
  - rank 8：`17028673/95189 Миска для животных`
  - `17028968/95238` 仍在 `rejected_blacklist_hits`
  - 结论：类目候选结果只作为人工确认辅助，**不自动写入 DB**，最终上架类目由人工决策。
- **Product 38 category/type 人工决策已完成**（2026-06-17）。
  - **推荐 category/type**：`17028673/95189 Миска для животных`（宠物碗）
  - **决策依据**：
    - 商品名称「360°旋转漏食盘 狗狗慢食碗 猫咪益智漏食玩具」指向慢食碗/益智漏食盘
    - 非电动、非定时自动喂食器，归类为「碗」更准确
    - 归类为 `Автокормушка`（自动喂食器）可能触发买家投诉（无电动功能）
  - **metadata 状态**：
    - `data/ozon_metadata/category_17028673_type_95189.json` 已生成
    - attributes 数量：35
    - `required_attribute_ids`：`[8229, 85, 9048]`
    - `attribute_metadata_missing` 已消除
  - **剩余风险**：
    - `import_safety_review_required` 仍保留
    - 原因：`category_id_source: inherited_parent`（category ID 从父节点继承）
  - **明确**：本结果只作为人工确认依据，**不自动写 DB**，**不自动上架**。
- **Product 38 corrected attribute draft v3 已完成**（2026-06-17）。
  - **v3 文件**：`data/product_38_attribute_draft_v3.md`（本地草案，不作为可提交成果）
  - **must_fill_ready**（必填已就绪）：
    - 8229 Тип = `95189` / `Миска для животных`
    - 85 Бренд = `126745801` / `Нет бренда`（无品牌，无需注册品牌）
    - 9048 Название модели = 建议使用 `Медленная кормушка для собак и кошек`（狗猫慢食碗，不误导为电动喂食器）
    - 4389 Страна-изготовитель = `90296` / `Китай`
  - **score_fill_ready**（可选已确认）：
    - 4967 Материал = `62015` / `Пластик`
    - 10096 Цвет товара = `61583` / `зеленый`
    - 4497 Вес с упаковкой, г = `830`
    - 4383 Вес товара, г = `660`
    - 5028 Вид миски = `11878` / `Интерактивная`
    - 4958 Предназначено для = `33746, 33754` / `Для собак, Для кошек`
  - **operator_default**（需运营确认）：
    - 8962 Единиц в одном товаре = `1`
    - 22270 Вид выпуска товара = `971417785` / `Фабричное производство`
    - 10400 Гарантия = `970856055` / `6 месяцев`
    - 4386 Упаковка = `85829` / `Коробка пластиковая`
  - **明确**：
    - 不注册品牌，使用 `Нет бренда`
    - 不写 DB
    - 不自动上架
    - v3 只是后续写入前草案
    - 写入前仍需最后 dry-run/preflight 校验

## Frozen / Do Not Advance Automatically

- LP-7 category/type is sealed. It is manual review only.
- Do not continue LP-7 category/type automation unless the user explicitly authorizes a new narrow task.

## Current Risks And Constraints

- Current git `HEAD` is not resolvable.
- The working tree has many untracked files.
- Do not commit, delete, or clean files casually from this state.
- Data artifacts should not be included in commits:
  - `data/collection_images/38/*`
  - `data/daily_ops/*`

## Current Test Runtime

- Use this Python for current tests:
  - `C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe`
- The plain `python` command may point at another environment and may not have `pytest`.

## Suggested Change Packages

A. Preflight manual image selection integration:
- `app/services/listing_preflight.py`
- `tests/test_listing_preflight.py`

B. Product 38 daily dry-run:
- `tools/run_daily_ozon_workflow.py`
- `tests/test_run_daily_ozon_workflow.py`

## Safety Boundary

- No real Ozon publish.
- No price mutation.
- No stock mutation.
- No warehouse mutation.
- No account/API write operation.
- No OCR, vision, or AI/provider run unless explicitly authorized.
- No 1688 batch collection unless explicitly authorized.

### GOAL-IMAGE-MVP Final Planning State（2026-06-19）

- Code commit: `31e24de feat: add goal image mvp final planning state report`.
- New field: `goal_image_mvp_final_planning_state_report`.
- Proposal path: `proposal["goal_image_mvp_final_planning_state_report"]`.
- Daily passthrough paths:
  - `readiness_overview["goal_image_mvp_final_planning_state_report"]`
  - `report["summary"]["goal_image_mvp_final_planning_state_report"]`
  - `report["goal_image_mvp_final_planning_state_report"]`
  - `candidate_queue["candidate_queue"][0]["goal_image_mvp_final_planning_state_report"]`
- State: planning complete; mock contract chain closed; real adapter implementation planning visible.
- Safety locks: `ready_for_real_adapter_implementation=False`, `ready_for_real_execution=False`, real adapter implementation is not authorized, and real image execution is forbidden.
- Daily sanitize preserves false semantics for execution/provider/image-read/implementation fields, with `planning_only=True`.
- Boundaries preserved: no real image read/processing/generation, OCR, vision, AI/provider, external API, DB, or Ozon/API access.

### Product 38 Listing Readiness Reconciliation（2026-06-19）

- Code commit: `2986268 feat: add product 38 listing readiness reconciliation`.
- New field: `product_38_listing_readiness_reconciliation_report`.
- Proposal path: `proposal["product_38_listing_readiness_reconciliation_report"]`.
- Daily passthrough paths:
  - `readiness_overview["product_38_listing_readiness_reconciliation_report"]`
  - `report["summary"]["product_38_listing_readiness_reconciliation_report"]`
  - `report["product_38_listing_readiness_reconciliation_report"]`
  - `candidate_queue["candidate_queue"][0]["product_38_listing_readiness_reconciliation_report"]`
- Reconciled state: pricing, Russian content, category/required attributes, guarded dry-run, operator review export, and image final planning state are visible in one report.
- Readiness locks:
  - `ready_for_operator_review=True`
  - `ready_for_publish=False`
  - `ready_for_real_execution=False`
- Remaining authorizations before publish: DB listing-field write, Ozon publish API write, and operator publish approval.
- Daily sanitize keeps publish/DB/Ozon/provider/image execution flags false with `planning_only=True` and `record_only=True`.
- Boundaries preserved: no real image read/processing/generation, OCR, vision, AI/provider, external API, DB, or Ozon/API access.

### Product 38 Publish Authorization Boundary（2026-06-19）

- Code commit: `0e43016 feat: add product 38 publish authorization boundary`.
- New field: `product_38_publish_authorization_boundary_report`.
- Proposal path: `proposal["product_38_publish_authorization_boundary_report"]`.
- Daily passthrough paths:
  - `readiness_overview["product_38_publish_authorization_boundary_report"]`
  - `report["summary"]["product_38_publish_authorization_boundary_report"]`
  - `report["product_38_publish_authorization_boundary_report"]`
  - `candidate_queue["candidate_queue"][0]["product_38_publish_authorization_boundary_report"]`
- Publish boundary state:
  - `ready_for_operator_review=True`
  - `ready_for_publish=False`
  - `ready_for_real_execution=False`
- Remaining explicit authorizations: DB listing-field write, Ozon publish API write, and operator publish approval.
- DB write, Ozon publish, image execution, and real adapter execution remain separately unauthorized/blocked.
- Daily sanitize keeps publish/DB/Ozon/provider/image/real-adapter execution flags false with `planning_only=True` and `record_only=True`.
- Boundaries preserved: no real image read/processing/generation, OCR, vision, AI/provider, external API, DB, or Ozon/API access.

### Product 38 Operator Review Packet Final（2026-06-19）
- Code commit: `df0fc36 feat: add product 38 operator review packet final`.
- New field: `product_38_operator_review_packet_final`.
- Proposal path: `proposal["product_38_operator_review_packet_final"]`.
- Daily passthrough paths:
  - `readiness_overview["product_38_operator_review_packet_final"]`
  - `report["summary"]["product_38_operator_review_packet_final"]`
  - `report["product_38_operator_review_packet_final"]`
  - `candidate_queue["candidate_queue"][0]["product_38_operator_review_packet_final"]`
- Operator packet summary covers pricing, Russian title/description, category/required attributes, guarded dry-run, operator review export, image final planning state, listing reconciliation, publish boundary, and remaining authorizations.
- Readiness locks:
  - `ready_for_operator_review=True`
  - `ready_for_publish=False`
  - `ready_for_real_execution=False`
- DB write, Ozon publish, image execution, and real adapter execution still require separate explicit authorization.
- Daily sanitize keeps publish/DB/Ozon/provider/image/real-adapter execution flags false with `planning_only=True`, `record_only=True`, and `human_intervention_required=False`.
- Boundaries preserved: no real image read/processing/generation, OCR, vision, AI/provider, external API, DB, or Ozon/API access.

### Product 38 Final Pre-Publish Read-Only Audit (2026-06-19)
- Current latest commits:
  - `df0fc36 feat: add product 38 operator review packet final`
  - `5834449 docs: record product 38 operator review packet final`
- Audit result:
  - operator review packet finalized
  - publish authorization boundary defined
  - listing readiness reconciled
  - image final planning state locked
  - `ready_for_operator_review=True`
  - `ready_for_publish=False`
  - `ready_for_real_execution=False`
  - DB write not authorized
  - Ozon publish not authorized
  - image execution blocked
  - real adapter execution not authorized
- Verification:
  - target pytest passed: `112 passed`
  - py_compile passed for proposal/daily/test files
  - `git diff --check` passed
- Conclusion:
  - Product 38 can request a user final publish authorization discussion.
  - Until explicit user authorization is given, DB write, Ozon publish, image execution, and real adapter execution remain forbidden.
- Boundaries preserved: no real image read/processing/generation, OCR, vision, AI/provider, external API, DB, or Ozon/API access.

### Product 38 Final Authorization Request (2026-06-19)
- Added `docs/PRODUCT_38_FINAL_AUTHORIZATION_REQUEST.md`.
- Product 38 final pre-publish audit has passed.
- `can_request_user_publish_authorization=True`.
- `actual_publish_allowed=False` until explicit authorization.
- Default authorization state:
  - DB listing field write: `DENY`
  - Ozon publish API write: `DENY`
  - real image execution: `DENY`
  - real adapter execution: `DENY`
- The authorization request document is record-only and requires explicit item-by-item user approval.
- Ambiguous phrases such as "continue", "ok", "proceed", or "move forward" do not authorize DB writes, Ozon publish, image execution, or adapter execution.
- Boundaries preserved: no real DB, Ozon/API, image read/processing/generation, OCR, vision, AI/provider, external API, real adapter, provider SDK, background task, or automatic publish entrypoint.

### Product 38 Authorization Decision Intake (2026-06-19)
- Added `docs/PRODUCT_38_AUTHORIZATION_DECISION_INTAKE.md`.
- No real action has been authorized.
- DB listing field write: `DENY` by default.
- Ozon publish API write: `DENY` by default.
- real image execution: `DENY` by default.
- real adapter execution: `DENY` by default.
- Ambiguous instructions do not count as authorization.
- Boundaries preserved: no real DB, Ozon/API, image read/processing/generation, OCR, vision, AI/provider, external API, real adapter, provider SDK, proposal field, daily field, business code, or tests.

### Product 38 Authorization Decision Guard (2026-06-19)
- Added `build_product_38_authorization_decision_guard(...)`.
- Empty input defaults every authorization item to `DENY`.
- Ambiguous instructions such as `继续`, `可以`, and `go ahead` do not count as authorization.
- Explicit `APPROVE` only records approval intent and does not execute.
- `actual_publish_allowed=False`.
- `execution_allowed=False`.
- DB, Ozon publish, image execution, real adapter execution, provider execution, and real execution remain blocked by default.
- Boundaries preserved: no real DB, Ozon/API, image read/processing/generation, OCR, vision, AI/provider, external API, real adapter, provider SDK, proposal field, daily field, or execution entrypoint.

### Product 38 Authorization Guard Visibility（2026-06-19）
- Code commit: `94ed358 feat: surface product 38 authorization decision guard`.
- Added `proposal["product_38_authorization_decision_guard"]`.
- Added daily passthrough paths:
  - `readiness_overview["product_38_authorization_decision_guard"]`
  - `report["summary"]["product_38_authorization_decision_guard"]`
  - `report["product_38_authorization_decision_guard"]`
  - `candidate_queue["candidate_queue"][0]["product_38_authorization_decision_guard"]`
- Proposal default input is empty, so all authorization decisions default to `DENY`.
- Daily visibility only passes through proposal guard data and sanitizes it; ambiguous instructions do not count as authorization.
- `actual_publish_allowed=False`.
- `execution_allowed=False`.
- DB, Ozon publish, image execution, real adapter execution, provider execution, and real execution remain blocked by default.
- Boundaries preserved: no real DB, Ozon/API, image read/processing/generation, OCR, vision, AI/provider, external API, real adapter, provider SDK, or execution entrypoint.

## Product 38 Explicit Authorization Decision Review

Current default: DENY

| Decision item | Allowed choices | Current decision | Real execution allowed | Notes |
|---|---|---|---|---|
| DB listing field write | APPROVE / DENY / DEFER | DENY | false | No DB write is allowed without explicit user authorization. |
| Ozon publish API write | APPROVE / DENY / DEFER | DENY | false | No real Ozon publish/API write is allowed without explicit user authorization. |
| real image execution | APPROVE / DENY / DEFER | DENY | false | No image read/process/generation is allowed without explicit user authorization. |
| real adapter execution | APPROVE / DENY / DEFER | DENY | false | No real adapter/provider execution is allowed without explicit user authorization. |

Guard result:

- ready_for_operator_review=True
- ready_for_publish=False
- ready_for_real_execution=False
- can_request_user_publish_authorization=True
- actual_publish_allowed=False
- execution_allowed=False

Authorization rule:

- Ambiguous instruction is not authorization.
- Planning, review, and docs do not unlock real execution.
- Every real execution category requires explicit APPROVE from the user.
- Human involvement is allowed only as exception fallback and final authorization boundary, not as a routine main flow.

## Product 38 Local DB Listing Field Write

- Sprint: `Product 38 Local Listing DB Write Sprint`.
- Authorization scope used: Product 38 local DB listing field write only.
- Local DB write completed with controlled writer `tools/product_38_local_listing_field_writer.py`.
- SQL scope: `update collected_products set ... where id = ?` with `id=38`; no full-table update and no DB dump/full table scan.
- Written fields:
  - `sell_price_rub=735.0`
  - `ozon_category_id=17028673` as local storage for `description_category_id`
  - `title_ru_seo` from `title_ru`
  - `rich_description` from `description_ru`
  - `keyword_ru`
  - `ozon_attributes._type_id=95189`
  - `ozon_attributes._required_attribute_ids=[8229, 85, 9048, 4389]`
  - `ozon_attributes.8229={"dictionary_value_id": 95189, "value": "Миска для животных"}`
  - `ozon_attributes.85={"dictionary_value_id": 126745801, "value": "Нет бренда"}`
  - `ozon_attributes.9048="Миска для медленного кормления"`
  - `ozon_attributes.4389={"dictionary_value_id": 90296, "value": "Китай"}`
- Preserved existing `ozon_attributes.season` and `_attribute_sources.season`.
- Preflight core verification after write:
  - `payload_generated=True`
  - `ready_for_dry_run=True`
  - `ready_for_high_quality_submit=True`
  - `quality_level=HIGH`
  - `score=100`
  - `blockers=[]`
  - payload `description_category_id=17028673`, `type_id=95189`, `price="735"`
- Safety state after write:
  - `actual_publish_allowed=False`
  - Ozon publish/API execution allowed: `False`
  - image execution allowed: `False`
  - adapter execution allowed: `False`
- Ozon publish/API, image execution, and real adapter execution remain `DENY`.

## Product 38 Final Ozon Payload Preview Freeze

- Sprint: `Product 38 Final Ozon Payload Freeze Sprint`.
- Artifact generated: `data/operator_acceptance/product_38_final_ozon_payload_preview.json`.
- Source commit captured in artifact: `6b442ca`.
- Exporter: `tools/export_product_38_final_ozon_payload_preview.py`.
- DB access scope: read-only SQLite URI, single Product 38 row only, SQL `select * from collected_products where id = ?`.
- Payload result:
  - `payload_generated=True`
  - `ready_for_dry_run=True`
  - `ready_for_high_quality_submit=True`
  - `quality_level=HIGH`
  - `score=100`
  - `blockers=[]`
  - `warnings=["可选属性 9 项", "俄文描述不足 500 字符或质量不足，会拉低内容评级"]`
- Field summary:
  - `sell_price_rub=735.0`
  - `description_category_id=17028673`
  - `ozon_category_id=17028673`
  - `type_id=95189`
  - `title_ru` present
  - `description_ru` present
  - `keyword_ru` present
  - required attributes present: `8229`, `85`, `9048`, `4389`
- Execution guards remain locked:
  - `actual_publish_allowed=False`
  - `ozon_api_allowed=False`
  - `db_write_allowed=False`
  - `image_execution_allowed=False`
  - `real_adapter_execution_allowed=False`
- Next step requires a separate user authorization sprint for any Ozon API test.
- Boundaries preserved: no real Ozon/API, publish, price/stock/warehouse/account operation, DB write, DB dump/full scan, image read/process/generation, `data/collection_images` read, OCR, vision, AI/provider, external API, secrets/profile/localStorage read, or real adapter execution.

## Product 38 Optional Attributes Completion

- Sprint: `Product 38 Optional Attributes Completion Sprint`.
- Authorization scope used: Product 38 local DB `ozon_attributes` optional attribute write only.
- Controlled writer path: `tools/product_38_local_listing_field_writer.py --product-id 38 --optional-attributes-only --apply`.
- SQL scope: `update collected_products set ozon_attributes = ? where id = ?` with `id=38`; no full-table update and no DB dump/full table scan.
- Filled optional attribute:
  - `5028 Вид миски = {"dictionary_value_id": 11878, "value": "Интерактивная"}`
  - Source: Product 38 accepted slow-feeder/interactive bowl classification plus cached metadata `data/ozon_metadata/category_17028673_type_95189.json`.
- Preserved existing required attributes `8229`, `85`, `9048`, `4389`, `_type_id=95189`, `_required_attribute_ids`, and existing `season`.
- Deferred optional attributes:
  - Color/material/quantity/package/video/warranty-style optional fields remain unfilled when there is no current Product 38 fact or stable local evidence.
  - No capacity, dimensions, material, non-slip claim, certification, medical claim, universal-pet claim, stock/logistics/platform promise was invented.
- Final payload preview regenerated: `data/operator_acceptance/product_38_final_ozon_payload_preview.json`.
- Payload result after regeneration:
  - `payload_generated=True`
  - `ready_for_dry_run=True`
  - `ready_for_high_quality_submit=True`
  - `quality_level=HIGH`
  - `score=100`
  - `blockers=[]`
  - optional warning count: `9 -> 0`
  - remaining warning: Russian description is under 500 characters or quality is insufficient.
- Safety state remains locked:
  - `actual_publish_allowed=False`
  - Ozon publish/API: `DENY`
  - DB write after this sprint: `DENY`
  - image execution: `DENY`
  - real adapter execution: `DENY`
- Next step: Product 38 Russian Description Quality Lift Sprint.
- Boundaries preserved: no real Ozon/API, publish, price/stock/warehouse/account operation, image read/process/generation, `data/collection_images` read, OCR, vision, AI/provider, external API, secrets/profile/localStorage read, or real adapter execution.

## Product 38 Listing Preflight Package Build (2026-06-20)

- Sprint: `Product 38 Listing Preflight Package Build Sprint`.
- Authorization scope used: read Product 38 local DB single row, read collection_images JSON metadata, build local listing_preflight package only.
- Script created: `tools/build_product_38_listing_preflight_package.py`.
- Package generated: `data/listing_preflight/LP-38-20260620040821/`.
- Package contents:
  - `payload.json`: Ozon API v3/product/import payload with 11 images, 13 attributes, Russian description.
  - `preflight_report.json`: score=100, quality_level=HIGH, all gates passed.
  - `operational_package.json`: pre-listing optimization package with gates and recommendations.
- Preflight result:
  - `run_id=LP-38-20260620040821`
  - `payload_generated=True`
  - `ready_for_dry_run=True`
  - `ready_for_high_quality_submit=True`
  - `score=100`
  - `quality_level=HIGH`
  - `blockers=[]`
  - `vision_evidence_recognized=True`
  - `manual_image_selection_recognized=True`
- Guarded submit dry-run executed: `tools/execute_product_38_guarded_dry_run.py`.
- Dry-run result:
  - mode=dry_run
  - ozon_write_performed=False
  - Operational gates failed: profit, profit_model, blue_ocean, risk_score (commercial risks, not listing blockers).
  - Listing-level gates all passed.
  - No Ozon API was called.
  - No stock/warehouse fields in payload.
- Safety state:
  - `actual_publish_allowed=False`
  - `ozon_api_called=False`
  - `db_write_performed=False`
  - `image_files_read=False`
- Boundaries preserved: no real Ozon/API, publish, price/stock/warehouse/account operation, image file read (only JSON metadata), OCR, vision, AI/provider, external API, secrets/profile/localStorage read, or real adapter execution.

## 1688 Multi-Evidence Attribute Enrichment Plan

- Sprint: `1688 Multi-Evidence Attribute Enrichment Planning Sprint`.
- Added docs-only plan: `docs/1688_MULTI_EVIDENCE_ATTRIBUTE_ENRICHMENT_PLAN.md`.
- Purpose: define future 1688 multi-evidence enrichment rules for optional Ozon attributes without guessing facts.
- Product 38 payload state is unchanged:
  - `payload_generated=True`
  - `ready_for_high_quality_submit=True`
  - `quality_level=HIGH`
  - `score=100`
  - `blockers=[]`
- Product 38 deferred optional fields are now documented for future evidence collection:
  - `color`
  - `material`
  - `quantity`
  - `package`
  - `video`
  - warranty-style optional fields
- Core rules:
  - no evidence means no attribute write
  - `local_ozon_metadata_dictionary` validates allowed values only and does not prove product facts
  - single weak evidence does not write key optional attributes
  - conflicting evidence enters `defer`
  - image/OCR/vision evidence requires future separate authorization
  - `operator_confirmed` is exception fallback / final boundary only, not routine main flow
- Future collector route: structured params, SKU option evidence, evidence normalizer, Ozon attribute mapper, conflict resolver, and DB write only after explicit authorization.
- Boundaries preserved: no real 1688 access, Ozon/API, external API, DB write, DB dump/full scan, image read/process/generation, `data/collection_images` read, OCR, vision, AI/provider, secrets/profile/localStorage read, or real adapter execution.

## Product 38 Russian Description Quality Lift

- Sprint: `Product 38 Russian Description Quality Lift Sprint`.
- Authorization scope used: Product 38 local DB `rich_description` / `description_ru` write only.
- Controlled writer path: `tools/product_38_local_listing_field_writer.py --product-id 38 --description-only --apply`.
- SQL scope: `update collected_products set rich_description = ? where id = ?` with `id=38`; no full-table update and no DB dump/full table scan.
- Description length after write: `758` characters.
- Final payload preview regenerated: `data/operator_acceptance/product_38_final_ozon_payload_preview.json`.
- Payload result after regeneration:
  - `payload_generated=True`
  - `ready_for_dry_run=True`
  - `ready_for_high_quality_submit=True`
  - `quality_level=HIGH`
  - `score=100`
  - `blockers=[]`
  - `warnings=[]`
- Safety state remains locked:
  - `actual_publish_allowed=False`
  - Ozon publish/API: `DENY`
  - DB write after this sprint: `DENY`
  - image execution: `DENY`
  - real adapter execution: `DENY`
- Next step: Product 38 Ozon API Test Authorization Sprint requires separate explicit user authorization.
- Boundaries preserved: no real Ozon/API, publish, price/stock/warehouse/account operation, image read/process/generation, `data/collection_images` read, OCR, vision, AI/provider, external API, secrets/profile/localStorage read, or real adapter execution.

## Product 38 Operational Gates Reclassification (2026-06-20)

- Sprint: `Product 38 Operational Gates Reclassification Sprint`.
- Authorization scope used: modify `app/services/guarded_ozon_submit.py` gate classification only.
- Gate reclassification:
  - **Listing safety gates (hard blockers)**:
    - `supply`, `cost`, `sku_stability`, `supplier_stability`, `logistics`, `attributes`, `listing_facts`, `selling_points`, `keywords`, `title_quality`, `content`, `image_plan`, `compliance`
  - **Advisory market gates (warnings only)**:
    - `profit`, `profit_model`, `blue_ocean`, `risk_score`, `market_demand`, `competition`, `conversion`, `ozon_price_band`, `ozon_search_volume`, `ozon_competition`, `ozon_review_risk`, `market_evidence`, `market_keyword_alignment`, `content_keyword_alignment`
- Behavior change:
  - Failed listing safety gates => raise `GuardedSubmitError` and block submit
  - Failed advisory market gates => do not raise, record as `advisory_gate_failures` and `advisory_warnings`
  - Unknown gate failures => treated as hard blockers for safety
- Product 38 guarded submit dry-run result after reclassification:
  - `run_id=LP-38-20260620040821`
  - `success=True`
  - `mode=dry_run`
  - `ozon_write_performed=False`
  - `listing_safety_gate_failures=[]`
  - `advisory_gate_failures=["blue_ocean", "profit", "profit_model", "risk_score"]`
  - `advisory_warnings`: 4 warnings recorded for failed advisory gates
- Safety state remains locked:
  - `actual_publish_allowed=False`
  - Ozon publish/API: `DENY`
  - `confirmation_token` logic unchanged
  - `mode=real` logic unchanged
  - `category/type/required attributes` checks unchanged
- Tests: 38 passed in `test_guarded_submit.py`, 68 passed in `test_listing_preflight.py` + `test_pre_listing_optimization.py`
- Boundaries preserved: no real Ozon/API, publish, price/stock/warehouse/account operation, image read/process/generation, `data/collection_images` read, OCR, vision, AI/provider, external API, secrets/profile/localStorage read, or real adapter execution.

## Product 38 Ozon API Test Authorization Preparation (2026-06-20)

- Sprint: `Product 38 Ozon API Test Authorization Preparation Sprint`.
- Authorization scope used: prepare authorization precheck documentation only.
- Precheck artifact generated: `data/operator_acceptance/product_38_ozon_api_test_authorization_precheck.json`.
- Precheck status:
  - `authorization_status=PENDING_USER_AUTHORIZATION`
  - `ozon_api_test: NOT_AUTHORIZED`
  - `ozon_publish_write: NOT_AUTHORIZED`
  - `db_write: NOT_AUTHORIZED` (completed in prior sprint)
  - `image_execution: NOT_AUTHORIZED`
  - `real_adapter_execution: NOT_AUTHORIZED`
  - `external_api: NOT_AUTHORIZED`
- Authorization request items defined:
  - `ozon_api_test_authorization` (default DENY)
  - `ozon_publish_write_authorization` (default DENY)
  - `image_execution_authorization` (default DENY)
  - `real_adapter_execution_authorization` (default DENY)
- Forbidden actions clearly listed in precheck file.
- Allowed actions clearly listed: documentation generation, file reads, dry-run commands.
- Ambiguous phrases not accepted as authorization: "continue", "ok", "proceed", "move forward", "可以", "继续", "好的".
- Safety state:
  - `actual_publish_allowed=False`
  - `no_real_api_calls_made=True`
  - `record_only=True`
  - `human_intervention_required=False`
- Boundaries preserved: no real Ozon/API, publish, price/stock/warehouse/account operation, image read/process/generation, OCR, vision, AI/provider, external API, secrets/profile/localStorage read, or real adapter execution.

## Product 38 Ozon Product Card Create Attempt (2026-06-20)

- Sprint: `Product 38 Ozon Product Card Create Sprint`.
- Authorization scope used: create Product 38 Ozon product card via `v3/product/import`, no stock write.
- Script created: `tools/execute_product_38_ozon_product_card_create.py`.
- Execution attempted: real mode with confirmation token `CREATE_CARD:LP-38-20260620040821`.
- **Result: BLOCKED by Ozon API rate limit (429)**.
- Ozon error:
  - `code: 8`
  - `message: "You have reached request rate limit per second"`
- Product card create: **not submitted** due to rate limit.
- Stock update: **not performed** (rate limit blocked before any API call).
- Stock quantity set: `0` (no stock mutation).
- Stock endpoint called: `false`.
- Result file: `data/operator_acceptance/product_38_ozon_product_card_create_result.json`.
- Retry suggested: wait at least 60 seconds before retry.
- Safety state:
  - `stock_update_performed=false`
  - `stock_endpoint_called=false`
  - `stock_quantity_set=0`
  - No stock mutation was attempted or performed.
- Boundaries preserved: no stock write, no stock endpoint call, no price/stock/warehouse mutation, no DB write, no DB dump/full scan, no image read/process/generation, OCR, vision, AI/provider, external API (except Ozon API which hit rate limit), secrets/profile/localStorage read, or real adapter execution.

## Product 38 Official Ozon Import Workflow Alignment (2026-06-20)

- Sprint: `Product 38 Official Ozon Product Import Workflow Alignment Sprint`.
- Scope: official-doc alignment and local static inspection only; no Ozon API calls were executed in this sprint.
- Official sources checked:
  - Ozon Seller API reference anchor: `https://docs.ozon.ru/api/seller/#operation/ProductAPI_ImportProductsV3`
  - Ozon Seller API reference anchor: `https://docs.ozon.ru/api/seller/#operation/ProductAPI_GetUploadQuota`
  - Ozon Seller API reference anchor: `https://docs.ozon.ru/api/seller/#operation/ProductAPI_GetImportProductsInfo`
  - Ozon Seller API reference anchor: `https://docs.ozon.ru/api/seller/#operation/ProductAPI_GetProductInfoList`
  - Ozon Seller API reference anchor: `https://docs.ozon.ru/api/seller/#operation/ProductAPI_ProductsStocksV2`
  - Ozon developer article: `https://dev.ozon.ru/start/294-Avtomaticheskii-import-i-obnovlenie-tovarov-v-Seller-API/`
- Evidence caveat: official docs anchors were reachable, but full Swagger/page body fetch was unstable from the local session. Treat this as official endpoint/operation alignment, not a complete reprint of official schema text.
- Official-flow conclusion:
  - `/v3/product/import` is the correct product-card create/update endpoint family for Seller API import.
  - `/v4/product/info/limit` should be checked before another real import attempt to distinguish available create/update quota from plain request throttling.
  - `/v1/product/import/info` should be used after a successful import response returns `task_id`; the current blocked attempt returned `task_id=null`, so there is no task to query yet.
  - `/v3/product/info/list` or the current official product info/list endpoint should be used after import task completion to verify final product-card state.
  - Stock should remain separate from product-card import; project client uses `v2/products/stocks/import` for stock updates, and Product 38 stock remains `0`.
- Current implementation:
  - `OzonAPIClient.create_product()` calls `v3/product/import`.
  - `OzonAPIClient.get_product_import_status(task_id)` already calls `v1/product/import/info`.
  - `OzonAPIClient.get_product_info_list(product_ids)` already calls `v3/product/info/list`.
  - `OzonAPIClient.update_products_stocks(items)` already calls `v2/products/stocks/import`.
  - No `OzonAPIClient.get_product_info_limit()` / `/v4/product/info/limit` method was found.
  - `guarded_submit_preflight()` supports `mode="real"` with confirmation token `CREATE_CARD:{run_id}`.
  - `build_card_create_item()` strips `stock`, `stocks`, `warehouse`, and `warehouse_id`.
  - Real submit path does not currently run official quota/limit precheck before import.
  - Real submit path does not currently query import-task status after a successful `task_id`.
- Payload checked: `data/listing_preflight/LP-38-20260620040821/payload.json`.
  - Required fields present: `description_category_id`, `type_id`, `offer_id`, `name`, `price`, `currency_code`, `vat`, `weight`, `weight_unit`, `dimension_unit`, `depth`, `height`, `width`, `primary_image`, `images`, `attributes`.
  - `images_count=11`.
  - `attributes_count=13`.
  - Forbidden stock/warehouse fields present: none.
- 429 diagnosis:
  - The persisted Ozon error text is `code=8`, `message="You have reached request rate limit per second"`.
  - Most likely immediate cause: per-second request throttle.
  - Because 3 attempts still ended in 429 and the workflow lacks `/v4/product/info/limit`, do not continue retrying `/v3/product/import` blindly.
  - Next recommended sprint: `Product 38 Ozon Product Info Limit Check Sprint`, limited to a single authorized `/v4/product/info/limit` read/check and no product import.
- Minimal future implementation plan:
  - Add `OzonAPIClient.get_product_info_limit()`.
  - Add guarded product-card create precheck that records quota/operation limits before `/v3/product/import`.
  - Reuse existing `get_product_import_status(task_id)` after successful import submission.
  - Reuse existing `get_product_info_list(...)` for final product-card verification.
  - Add a local/import-result query tool that does not retry import.
- Safety boundary preserved: this alignment sprint did not call `/v3/product/import`, did not call stock endpoints, did not set stock, did not run daily workflow or auto listing, did not read secrets/profile/localStorage, did not read image binaries, did not use OCR/vision/AI/provider, did not use `git add .`, and did not push.

## Product 38 Ozon Product Info Limit Check (2026-06-20)

- Sprint: `Product 38 Ozon Product Info Limit Check Sprint`.
- Preceding workflow-alignment docs commit: `daed41e docs: align product 38 ozon import workflow with official docs`.
- Client method added: `OzonAPIClient.get_product_info_limit()`.
- Tool added: `tools/check_product_38_ozon_product_info_limit.py`.
- Authorized endpoint executed once: `/v4/product/info/limit`.
- Result file: `data/operator_acceptance/product_38_ozon_product_info_limit_check.json`.
- Execution result:
  - exit code: `1` because Ozon returned an error response.
  - `rate_limited=true`.
  - Ozon response summary: `code=8`, `message="You have reached request rate limit per second"`.
  - `remaining_create_limit=null`.
  - `remaining_update_limit=null`.
  - `operation_limits=null`.
- Interpretation:
  - `/v4/product/info/limit` was also blocked by Ozon per-second request throttling.
  - This run cannot confirm whether product create/update quota is available or exhausted.
  - Evidence now supports account/API-level per-second throttling more strongly than product upload quota exhaustion.
  - Do not immediately retry `/v3/product/import`.
  - Recommended next action: pause all Ozon API requests for a longer cooldown window, then run a single limit-check sprint again before any future Product 38 import retry.
- Safety boundary preserved: this sprint did not call `/v3/product/import`, did not execute product import/create, did not call stock endpoints, did not set stock, did not run daily workflow or auto listing, did not read secrets/profile/localStorage, did not read image binaries, did not use OCR/vision/AI/provider, did not use `git add .`, and did not push.

## Ozon API Credentials and Header Sanity Check (2026-06-20)

- Sprint: `Ozon API Credentials and Header Sanity Check Sprint`.
- User-side Seller UI evidence: product-card quota appears sufficient (`add per 24h=100`, `update/change=2000`), so current Product 38 429 should not be prioritized as product upload quota exhaustion.
- Current error evidence remains Ozon `code=8`, `message="You have reached request rate limit per second"` from both `/v3/product/import` and `/v4/product/info/limit`.
- Client/header findings:
  - `OzonAPIClient` uses `settings.ozon_client_id`, `settings.ozon_api_key`, and `settings.ozon_api_base`.
  - Headers are `Client-Id`, `Api-Key`, and `Content-Type: application/json`.
  - Base URL host is `api-seller.ozon.ru`.
  - Endpoint construction is `base_url + "/" + endpoint`.
- Credential source:
  - `app.config.Settings` maps `OZON_CLIENT_ID`, `OZON_API_KEY`, and optional `OZON_API_BASE` through pydantic settings/environment/.env loading.
  - Product 38 import and limit-check tools use the same `OzonAPIClient` path, so a stale runtime environment can affect both.
  - Current process environment had `OZON_CLIENT_ID` and `OZON_API_KEY` present during masked inspection; this creates real old-key risk if a terminal was opened before local credential replacement.
- Added safe local tool: `tools/check_ozon_api_credentials_masked.py`.
  - It prints only host/header names, presence, lengths, and masked credential values.
  - It does not call Ozon API, does not print full secrets, and does not perform product import or stock update.
- Masked local result:
  - `base_url_host=api-seller.ozon.ru`.
  - `client_id_present=true`, `client_id_length=7`, masked as short secret (`***`).
  - `api_key_present=true`, `api_key_length=36`, masked as first/last 4 only.
  - `process_environment_present.client_id=true`, `process_environment_present.api_key=true`, `process_environment_present.api_base=false`.
- Next recommended route:
  - User regenerates the Ozon API key in Seller API/API keys.
  - User replaces local `OZON_CLIENT_ID` / `OZON_API_KEY` values without sharing them.
  - Close old terminals and reopen PowerShell so stale environment variables are not reused.
  - Run `py -3.14 tools\check_ozon_api_credentials_masked.py`.
  - Only after confirming replacement, run one `/v4/product/info/limit` probe before any future `/v3/product/import` retry.
- Safety boundary preserved: this sprint did not call Ozon API, did not call `/v3/product/import`, did not execute product creation/import, did not call stock endpoints, did not set stock, did not run daily workflow or auto listing, did not print full secrets, did not read/display `.env` plaintext, did not read cookies/profile/localStorage, did not use `git add .`, and did not push.

## Product 38 New Ozon API Key Verification and Import Probe (2026-06-20)

- Sprint: `Product 38 New Ozon API Key Verification and Import Probe Sprint`.
- Worktree cleanup: restored prior `TASK_BRIEF.md` noise, then regenerated/read the current task brief per low-usage entry rules; `TASK_BRIEF.md` remains non-committable and should be restored before commit.
- Commit precheck: latest history includes `8dba80f chore: add masked ozon api credential check`, `282b9e9 feat: add product 38 ozon product info limit check`, and `1cbdf01 feat: add product 38 ozon product card create tool (blocked by rate limit)`.
- Masked credential check executed with `tools/check_ozon_api_credentials_masked.py`.
- Result:
  - `base_url_host=api-seller.ozon.ru`.
  - headers still include `Client-Id`, `Api-Key`, `Content-Type`.
  - `client_id_present=true`, `client_id_length=7`.
  - `api_key_present=true`, `api_key_length=36`.
  - `api_key_masked` remained the previous masked value `bf9f...6a49`.
  - `process_environment_present.client_id=true`, `process_environment_present.api_key=true`.
- Diagnosis:
  - The current Codex process/runtime environment is still reading the old Ozon API key.
  - Because masked key did not change from the previous run, the sprint stopped before any Ozon API probe.
  - Likely boundary: the user may have replaced credentials in a new PowerShell, but the running Codex desktop/session process still inherited or cached the old environment.
- Execution skipped:
  - `/v4/product/info/limit` was not called.
  - `/v3/product/import` was not called.
  - Product 38 import was not attempted.
- Next recommendation:
  - Restart the Codex desktop/session process or launch Codex from an environment that already contains the new `OZON_CLIENT_ID` / `OZON_API_KEY`.
  - Re-run `py -3.14 tools\check_ozon_api_credentials_masked.py`.
  - Continue only if masked key differs from `bf9f...6a49`.
- Safety boundary preserved: no full secret was printed into docs, no `.env` plaintext was read/displayed, no Ozon API call was made, no stock endpoint/quantity was touched, no daily workflow or auto listing was run, no `git add .`, and no push.

## Ozon API Runtime Environment Refresh Verification (2026-06-20)

- Sprint: `Ozon API Runtime Environment Refresh Verification Sprint`.
- Workspace precheck:
  - `git status --short --untracked-files=no` was initially clean.
  - Recent history includes `a24be44 docs: record product 38 new ozon api key probe`, `8dba80f chore: add masked ozon api credential check`, and `282b9e9 feat: add product 38 ozon product info limit check`.
  - `TASK_BRIEF.md` was regenerated/read for low-usage routing, then restored and must not be committed.
- Masked credential check:
  - Command: `py -3.14 tools\check_ozon_api_credentials_masked.py`.
  - `client_id_present=true`, `client_id_masked=***`, `client_id_length=7`.
  - `api_key_present=true`, `api_key_masked=bf9f...6a49`, `api_key_length=36`.
  - `credential_source=app.config.settings via pydantic environment/.env`.
  - `base_url_host=api-seller.ozon.ru`.
  - Headers: `Client-Id`, `Api-Key`, `Content-Type`.
- Decision:
  - Masked key did not change from `bf9f...6a49`.
  - Stop before `/v4/product/info/limit`.
  - Stop before `/v3/product/import`.
  - Product 38 import was not attempted.
- Current blocker: Codex runtime/session still inherits the old `OZON_API_KEY`; restart/launch Codex from an environment containing the new key before the next masked check.
- Safety boundary preserved: no full API key/token printed, no `.env` plaintext read/displayed, no Ozon API call, no product import/create, no stock endpoint, no stock quantity, no daily workflow, no auto listing, no `git add .`, no push, and no `TASK_BRIEF.md` commit.

## Ozon API Credential Source Root-Cause (2026-06-20)

- Sprint: `Ozon API Credential Source Root-Cause Sprint`.
- Added safe diagnostic tool: `tools/diagnose_ozon_api_credential_sources_masked.py`.
  - It checks process env, project `.env`, and final `app.config.settings` values.
  - It prints only presence, length, masked values, host names, and source priority.
  - It does not call Ozon API, product import, or stock endpoints.
- Diagnostic result:
  - process env `OZON_API_KEY_masked=bf9f...6a49`, length `36`.
  - project `.env` has `OZON_API_KEY_masked=9bb2...0b97`, length `36`.
  - resolved settings still has `api_key_masked=bf9f...6a49`.
  - `source_priority=process_env_overrides_dotenv`.
- Root cause: the current Codex process environment still contains the old Ozon API key and pydantic settings gives process env priority over `.env`; therefore editing `.env` alone is not enough while this Codex session is running with the stale env.
- Required user action:
  - Delete or update the Windows user/system environment variable `OZON_API_KEY` if it still holds the old key.
  - Completely restart Codex Desktop/session, or launch Codex from a PowerShell where `$env:OZON_API_KEY` is already the new key.
  - Re-run `py -3.14 tools\check_ozon_api_credentials_masked.py` and continue only if the mask differs from `bf9f...6a49`.
- Verification:
  - `py -3.14 -m py_compile tools\diagnose_ozon_api_credential_sources_masked.py` passed.
  - `py -3.14 -m pytest tests\test_ozon_api.py -q` passed `19/19`.
- Safety boundary preserved: no full API key/token printed, `.env` plaintext was not displayed or committed, no Ozon API call, no `/v4/product/info/limit`, no `/v3/product/import`, no stock endpoint, no stock quantity, no daily workflow, no auto listing, no `TASK_BRIEF.md` commit, no `git add .`, and no push.

## Ozon API New Key Effective Verification (2026-06-20)

- Sprint: `Ozon API New Key Effective Verification Sprint`.
- Workspace precheck: recent history includes `a0c5d5b chore: diagnose ozon api credential sources safely` and `9bf7af7 docs: record ozon api credential source still stale`.
- `TASK_BRIEF.md` was regenerated/read for the provider/API auth route, then restored; do not commit it.
- Masked credential check:
  - `client_id_present=true`, `client_id_masked=***`, `client_id_length=7`.
  - `api_key_present=true`, `api_key_masked=b6b4...d580`, `api_key_length=36`.
  - `credential_source=app.config.settings via pydantic environment/.env`.
  - `base_url_host=api-seller.ozon.ru`.
  - Headers: `Client-Id`, `Api-Key`, `Content-Type`.
- Decision: the key mask changed from the old `bf9f...6a49`, so the restarted Codex runtime no longer sees the stale key. It also does not match the prior `.env` diagnostic mask `9bb2...0b97`, which indicates the active process environment now supplies another/newer masked key.
- Limit check:
  - One sandboxed attempt could not connect because of local network restriction and returned no Ozon `response_status`.
  - One non-sandboxed `/v4/product/info/limit` check reached Ozon and returned rate limit error `code=8`, `message="You have reached request rate limit per second"`.
  - `rate_limited=true`, `remaining_create_limit=null`, `remaining_update_limit=null`, `operation_limits=null`.
- Import decision: stop after the limit check; `/v3/product/import` was not executed. Next Product 38 import must be a separate sprint after the limit endpoint is no longer rate limited.
- Safety boundary preserved: no full API key/token printed, no `.env` plaintext read/displayed, no product import/create, no stock endpoint, no stock quantity, no daily workflow, no auto listing, no `git add .`, and no push.

## Product 38 Ozon Rate Limit Cooldown Probe (2026-06-20)

- Sprint: `Product 38 Ozon Rate Limit Cooldown Probe Sprint`.
- Recent history check included `9a7b6a6 docs: record ozon api new key effective check`, `a0c5d5b chore: diagnose ozon api credential sources safely`, `8dba80f chore: add masked ozon api credential check`, `282b9e9 feat: add product 38 ozon product info limit check`, and `1cbdf01 feat: add product 38 ozon product card create tool (blocked by rate limit)`.
- `TASK_BRIEF.md` was regenerated/read for low-usage compliance, but its auto-route was stale/mismatched for this API cooldown task; it was restored and must not be committed.
- Masked smoke check:
  - `api_key_masked=b6b4...d580`, so the old `bf9f...6a49` key was not used.
  - `base_url_host=api-seller.ozon.ru`.
- Cooldown: more than 15 minutes elapsed since the prior Ozon API call before this probe.
- Limit probe:
  - Executed exactly one live `/v4/product/info/limit` request.
  - Result remained Ozon rate limited: `code=8`, `message="You have reached request rate limit per second"`.
  - `rate_limited=true`, `response_status=null`, `remaining_create_limit=null`, `remaining_update_limit=null`, `operation_limits=null`.
- Import decision: stop immediately; `/v3/product/import` was not executed, no Product 38 card was submitted, and no import status query was made.
- Safety boundary preserved: no full API key/token printed, no `.env` plaintext read/displayed, only Product 38, no bulk, no stock endpoint, no stock quantity, no daily workflow, no auto listing, no `TASK_BRIEF.md` commit, no `git add .`, and no push.

## Product 38 New Store Credential Configure and Controlled Submit (2026-06-20)

- Sprint: `Product 38 New Store Credential Configure and Controlled Submit Sprint`.
- Precheck history contained `a66cff7 docs: record product 38 ozon cooldown probe` and `9a7b6a6 docs: record ozon api new key effective check`.
- `TASK_BRIEF.md` was regenerated/read for low-usage compliance, but its auto-route remained stale/mismatched for this credential submit task; it was restored and must not be committed.
- Credential gate:
  - `OZON_CLIENT_ID` was set in the command process to `5089931`.
  - Masked credential check still resolved `api_key_masked=b6b4...d580`, not expected `511b...201f`.
  - `base_url_host=api-seller.ozon.ru`.
- Stop decision: `import_executed=false`, `stop_reason=runtime_still_using_old_store_credential`.
- `/v4/product/info/limit` was not executed.
- `/v3/product/import` was not executed.
- Safety preserved: no full API key/token printed, no `.env` plaintext read/displayed or committed, no product import/create, no stock endpoint, no stock quantity, no daily workflow, no auto listing, no `git add .`, and no push.

## Product 38 Ozon Import Result Query (2026-06-20)

- Sprint: `Product 38 Ozon Import Result Query Sprint`.
- Credential gate passed before the live query: `client_id=5089931`, `api_key_masked=511b...b01f`, `base_url_host=api-seller.ozon.ru`; old key masks `bf9f...6a49` and `b6b4...d580` were not active.
- Queried exactly once: `/v1/product/import/info` with `task_id=4879450823`.
- Result: `status=imported`, `success=true`, `failed=false`, `pending=false`, `offer_id=PLATFORM-38`, `ozon_product_id=5178756010`.
- Item issues: no fatal `item_errors`; Ozon returned 3 image warnings with `level=warning`: `primary_image_load_failed`, `pics_wrong_content_type`, and `some_image_failed`.
- Added narrow tool and test coverage:
  - `tools/check_product_38_ozon_import_result.py`.
  - `tests/test_check_product_38_ozon_import_result.py`.
  - The tool calls only `v1/product/import/info` with `retries=1`; it does not call `/v3/product/import` or stock endpoints.
- Result artifact: `data/operator_acceptance/product_38_ozon_import_result.json`.
- Stock safety preserved: `stock_update_performed=false`, `stock_endpoint_called=false`, `stock_quantity_set=0`.
- Stop decision: Product 38 card is created; do not set stock in this sprint. Next route is Product 38 Created Card Verification Sprint.
