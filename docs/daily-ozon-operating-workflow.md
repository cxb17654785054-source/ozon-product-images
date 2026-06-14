# Ozon Daily Operating Workflow

Updated: 2026-06-09

## Core Conclusion

The project goal is not LP-7 itself. LP-7 is a failure sample used to harden a repeatable daily Ozon operating system:

```text
Collect products
-> score and select objectively
-> group by product family
-> reuse category/type mappings
-> generate listing/table drafts
-> run local preflight
-> queue human exceptions
-> publish only after explicit authorization
-> monitor outcomes
-> feed results back into mappings and scoring
```

Final runtime target: Hermes is the only daily operating agent. Codex is a temporary build/migration/verification actor and must not be required after handoff.

## Daily Command Shape

The next implementation target is one local dry-run orchestrator command. It should execute the whole daily workflow without any Ozon write operation:

```powershell
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\run_daily_ozon_workflow.py `
  --mode dry-run `
  --output-dir data\daily_ops\YYYYMMDD
```

This command now exists and is the current Hermes handoff entry. Keep it dry-run by default; add scheduling only after the report artifacts and no-write flags are verified for the target run.

## State Machine

| Stage | Input | Output | Required Evidence |
|---|---|---|---|
| `collect` | 1688/local product pool | normalized candidate set | source URL, product facts, SKU facts, images |
| `score` | candidate set | ranked candidate queue | cost, profit, supplier, SKU, Ozon demand/competition evidence |
| `family-map` | ranked queue | auto-mapped families and review queue | `family_key`, accepted/rejected pairs, confidence, evidence source |
| `draft` | mapped candidates | local listing/table draft | Russian title/description, attributes, `85=Нет бренда`, no stock/warehouse |
| `preflight` | drafts | preflight packages and blockers | score, blockers, payload audit, safety flags |
| `exception` | blockers | human/Hermes task brief | minimal task, required fields, no secrets |
| `report` | all stage artifacts | daily JSON/Markdown report | counts, top picks, blocked reasons, next action |
| `learn` | import/status/manual evidence | mapping/scoring updates | no stale rejected pair reuse |

## Default Routing

1. Read `docs/PROJECT_LANDING_PLAN.md` and `todos.md`.
2. Query LLM Wiki for the current project-specific decision context.
3. Run the daily orchestrator once it exists.
4. If a category/type is known and high confidence, reuse the family mapping.
5. If a family is unknown or low confidence, send it to review queue, not SKU-by-SKU Seller UI work.
6. Use Online Table or official XLS only for cold-start calibration and exception evidence.
7. Keep Ozon API write paths paused unless the user gives a fresh exact confirmation token for that run.

## Safety Floor

- Default is local/read-only/preflight.
- No price, stock, warehouse, account setting, batch delete, or final upload mutation.
- Do not read cookies, tokens, localStorage, session storage, API keys, or passwords.
- Russian listing content stays Russian. Do not translate it back into Chinese inside JSON.
- Brand default remains `85=Нет бренда`.
- Do not reuse rejected LP-7 pair `17028968/95238`.

## Hermes Runtime

Hermes owns the normal daily run after handoff:

- read `PROJECT_LANDING_PLAN.md`, `todos.md`, and KnowledgeHub before action
- run the local dry-run orchestrator
- generate candidate queues, family review queues, local listing/table drafts, preflight results, and daily reports
- collect Online Table / official XLS / Seller backend evidence for exception families
- validate evidence through local gates and stop on blockers
- write KnowledgeHub updates for new findings, failures, templates, decisions, and safety boundaries
- prepare a human approval packet for any real mutation

Hermes task packet:

```text
Task:
Run one read-only or dry-run Ozon workflow step for one product family, SKU batch, or blocked stage.

Return:
- source path or page/entry name
- product family / SKU scope
- fields observed
- dynamic validation errors observed
- official XLS or table entry observed
- files produced, if any
- blockers and exact failure reason

Limits:
- no real publish
- no price/stock/warehouse/account mutation
- no secrets, cookies, tokens, localStorage, session, or API keys
- one attempt only if the failure is browser/session/tooling availability
```

Codex transition role: build the orchestrator, tests, templates, validators, and documentation, then hand the workflow to Hermes. Codex is not part of normal daily operation after that handoff.

Human role: approve or perform any real publish, upload, price, stock, warehouse, or account-setting mutation.

## Daily Report Contract

Each run should emit:

- `daily_ops_report.json`
- `daily_ops_report.md`
- `candidate_queue.json`
- `family_review_queue.json`
- `listing_drafts/`
- `preflight_results/`
- `blocked_reasons.json`

Minimum report metrics:

- candidates read
- candidates rejected by data quality
- top candidates selected
- auto-mapped families
- review-needed families
- drafts generated
- preflight pass/fail count
- write flags, all expected false in dry-run
- next smallest blocker

## Implementation Order

1. Create dependency/runtime manifest and standard Python command.
2. Create `tools/run_daily_ozon_workflow.py` as a dry-run state machine.
3. Add tests for idempotent rerun and no-write flags.
4. Emit daily artifacts under `data/daily_ops/<run_id>/`.
5. Wire existing scoring, family mapping, table adapter, and operator acceptance tools.
6. Only after the dry-run command is stable, add Hermes-run scheduling or a Hermes-invoked Windows task. Do not require Codex in the daily loop.
