# P0 Remediation Plan

## Goal

Make `D:\ozon\ozon-platform` diagnosable, recoverable, and reproducible before changing business behavior.

## Hard Boundaries

- No real Ozon publish.
- No price, stock, warehouse, account, upload, or batch delete mutation.
- No cookie, token, localStorage, session storage, API key, or password reads.
- No `.env` value printing.
- Russian listing JSON must remain Russian.

## Priority Order

1. Establish rollback boundary.
   - Preferred: initialize or attach a Git repository after runtime artifacts are ignored.
   - Temporary fallback: keep each patch small and reversible.
   - Verification: `git status --short` shows only intended source/docs/tooling files.

2. Add read-only environment diagnostics.
   - File: `scripts\doctor.ps1`.
   - Verification: `powershell -ExecutionPolicy Bypass -File scripts\doctor.ps1 -SkipPytestCollect`.

3. Converge Python dependencies.
   - Planned files: `pyproject.toml`, lock or generated requirements.
   - Verification: clean install in a fresh environment, then `pytest --collect-only -q`.

4. Disable default Chrome CDP startup from FastAPI lifespan.
   - Planned files: `app\main.py`, `app\config.py`, `.env.example`.
   - Desired behavior: backend startup does not launch Chrome unless explicitly enabled.
   - Verification: default app import/start path does not create a Chrome process; opt-in flag preserves local collector workflow.

5. Repair Docker build.
   - Planned files: `Dockerfile`, `docker-compose.yml`, dependency manifest.
   - Verification: `docker build` succeeds when Docker CLI is available.

6. Add minimal CI.
   - Planned file: `.github\workflows\ci.yml`.
   - Verification: install, static checks, `pytest --collect-only`, and smoke tests pass.

## Rollback

For this first batch, rollback is file-level:

- Revert `.gitignore` and `.dockerignore`.
- Delete `scripts\doctor.ps1`.
- Delete `docs\runbooks\environment.md`.
- Delete `docs\runbooks\p0-remediation-plan.md`.

No database, profile, `.env`, Chrome, Ozon account, price, stock, or listing state is modified by this batch.

