# Hermes Runtime Handoff Plan

Updated: 2026-06-09

## Core Conclusion

Final operation must be Hermes-only. Codex is a temporary transition actor used to build, migrate, test, and document the workflow; after handoff, Hermes must be able to run the daily dry-run workflow from disk artifacts and KnowledgeHub without Codex in the loop.

## Environment Findings

| Check | Result | Impact |
|---|---|---|
| `D:\ozon` Git repo | not a Git repo | high rollback and coordination risk |
| `D:\ozon\ozon-platform` Git repo | not a Git repo | high reproducibility risk |
| default `python` | Python 3.11.15 | mismatches project Python 3.14.4 |
| project Python | `C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe` -> Python 3.14.4 | use this in all commands |
| Node | v24.15.0 | available |
| npm | 11.12.1 | available |
| Git | 2.49.0.windows.1 | available |
| Docker | not in PATH | Docker Compose flow is not currently executable from shell |
| dependency manifest | no `requirements.txt`, `pyproject.toml`, `poetry.lock`, or `uv.lock` found at `ozon-platform` root | dependency reproducibility risk |

## GitHub / Tooling Decision

External tooling should not replace the current project yet:

| Tool Direction | Decision | Reason |
|---|---|---|
| `uv` | adopt first for dependency/runtime reproducibility | current repo has no dependency manifest or lockfile; `uv` fits the immediate problem better than a workflow platform |
| Prefect / Dagster style orchestration | library reference only | useful later for observability and scheduling, but too heavy before one local dry-run command exists |
| APScheduler | keep project-native | app already has scheduler service; use after dry-run command exists |
| Pandera | later, targeted | useful for candidate/listing dataframe contracts, but current gap is orchestration and reproducibility |
| Scrapy | evaluate only if 1688/Ozon collection volume outgrows existing collectors | strong crawling framework, but switching collectors now risks drift |
| Playwright / Chrome automation | exception-only | Seller UI is for cold-start evidence, not daily SKU processing |
| Prometheus / OpenTelemetry | keep Prometheus first | project already exposes metrics |
| Hamilton-style dataflow | later, optional | good fit if scoring/mapping logic becomes hard to trace, not needed before the first daily state machine |

## Runtime Skills

Hermes daily runtime should use these capabilities or their Hermes equivalents:

- `llm-wiki`: query KnowledgeHub before uncertain, blocked, or safety-sensitive work.
- `source-command-todo`: keep `todos.md` as active work-order tracker.
- `security-review`: apply before API, browser, credential, or write-path changes.
- `systematic-debugging`: use after unexpected failures.
- `verification-before-completion`: use before claiming completion.

Codex may use additional implementation skills only during the transition phase.

## Library Skills

Keep searchable, not default-loaded:

- `browser:control-in-app-browser`: local UI checks.
- `chrome:control-chrome`: only when existing browser state is explicitly in scope.
- `deep-research`: market/tooling research.
- `dispatching-parallel-agents`: bounded independent tasks.
- `documentation-lookup`: current library docs.
- `github:github`: repo/PR work.
- `backend-patterns`: architecture reference.
- `frontend-patterns`: UI reference.

## Immediate Handoff Backlog

1. Initialize or locate the true Git root before broad code changes.
2. Standardize commands on Python 3.14.4.
3. Add `pyproject.toml`, `.python-version`, and a lock strategy, preferably with `uv`.
4. Build `tools/run_daily_ozon_workflow.py` as a Hermes-callable local dry-run orchestrator.
5. Persist workflow state under `data/daily_ops/<run_id>/`.
6. Add idempotency and no-write tests.
7. Add Hermes-run scheduling or a Hermes-invoked Windows task only after the dry-run command passes repeatedly.
8. Write a handoff runbook that lets Hermes resume from `PROJECT_LANDING_PLAN.md`, `todos.md`, KnowledgeHub, and the latest `data/daily_ops/<run_id>/` report.

## Non-Goals

- Do not add Airflow/Dagster/Prefect now.
- Do not browse Seller backend unless the task explicitly requires it.
- Do not convert LP-7 into the whole project goal.
- Do not automate real publish, price, stock, warehouse, or account mutation without exact user confirmation.
- Do not design daily operation with Codex as a permanent required agent.

## Verification Commands Used

```powershell
git -C D:\ozon status --short
git -C D:\ozon\ozon-platform status --short
python --version
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe --version
node --version
npm --version
git --version
docker --version
rg --files -g '!**/.tmp/**' -g '!**/.pytest_cache/**' -g '!**/pytest-*/**' -g '!**/tmp/**' -g '!**/tmp2/**' D:\ozon\ozon-platform
```
