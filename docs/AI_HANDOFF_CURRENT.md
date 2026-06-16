# AI_HANDOFF_CURRENT.md - ozon-platform current handoff

Last updated: 2026-06-14

This file records only the current handoff state. Historical decisions and detailed background should be checked through LLM Wiki / KnowledgeHub when needed.

Latest strategic roadmap: `docs/OZON_SEMI_AUTO_LISTING_AND_OPERATIONS_ROADMAP.md`. Phase 1 is semi-automatic safe listing, not proving in advance that a product will sell; market evidence is soft evidence by default.

Product 38 is currently positioned as `high_risk_listing`（高风险测试上架）/链路跑通样品, not as a market-proven product. `market_avg_price` / `search_count` / `seller_count` / `conversion_rate` are soft evidence（软证据/风险提醒）and should not block dry-run（模拟运行）as hard blocker（硬阻断）by default.

---

## Closed State

- Product 38 image selector manual review v1 is closed.
- `data/collection_images/38/manual_selection.json` is connected to listing preflight.
- `preflight_report.json` outputs `manual_image_selection_recognized=true`.
- `operational_package.json` contains the `manual_image_selection` summary.
- Product 38 local daily dry-run supports `--product-id 38`.
- `daily_ops_report.json` and `daily_ops_report.md` include Product 38 and `manual_image_selection` status.
- Product 38 daily report safety flags are all `false`.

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
