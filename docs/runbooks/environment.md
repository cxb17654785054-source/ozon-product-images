# Environment Doctor Runbook

## Purpose

Use `scripts\doctor.ps1` to inspect the local development environment without starting services, opening Chrome, reading `.env` values, or touching Ozon write paths.

## Command

```powershell
powershell -ExecutionPolicy Bypass -File scripts\doctor.ps1
```

Fast mode without test collection:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\doctor.ps1 -SkipPytestCollect
```

## Safety Boundaries

- Do not print `.env` contents.
- Do not read cookies, tokens, localStorage, session storage, API keys, or passwords.
- Do not start the FastAPI app from this diagnostic.
- Do not start Chrome or load the browser extension from this diagnostic.
- Do not run real Ozon publish, price, stock, warehouse, account, upload, or delete actions.

## What The Doctor Checks

- Python executable and version.
- Dependency manifest and lock file presence.
- Git repository boundary.
- Docker CLI presence and Dockerfile dependency references.
- CI file presence.
- `.env` and `.env.example` metadata only.
- Chrome profile directories, SQLite files, and temp/test artifacts inside the project tree.
- Optional pytest collection count.

## Current Known Baseline

As of the first P0 audit pass:

- `ozon-platform` is not a Git repository.
- `Dockerfile` references `requirements.txt`, but the file is missing.
- No `pyproject.toml`, `requirements.txt`, `uv.lock`, or equivalent Python lock file exists in the main platform.
- `pytest --collect-only -q` collects 624 tests.
- Runtime artifacts, Chrome profiles, SQLite files, and pytest temp directories are present inside the project tree.

