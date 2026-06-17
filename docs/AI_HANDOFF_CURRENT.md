# AI_HANDOFF_CURRENT.md - ozon-platform current handoff

Last updated: 2026-06-17

This file records only the current handoff state. Historical decisions and detailed background should be checked through LLM Wiki / KnowledgeHub when needed.

Latest strategic roadmap: `docs/OZON_SEMI_AUTO_LISTING_AND_OPERATIONS_ROADMAP.md`. Phase 1 is semi-automatic safe listing, not proving in advance that a product will sell; market evidence is soft evidence by default.

Product 38 is currently positioned as `high_risk_listing`（高风险测试上架）/链路跑通样品, not as a market-proven product. `market_avg_price` / `search_count` / `seller_count` / `conversion_rate` are soft evidence（软证据/风险提醒）and should not block dry-run（模拟运行）as hard blocker（硬阻断）by default.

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
