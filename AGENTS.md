# Highest Priority: Ozon Default Low-Usage Mode

For any task involving `D:\ozon`, `ozon-platform`, Ozon, 1688 collection, KnowledgeHub, LLM Wiki, or GBrain, automatically use low-usage mode. This applies even when the user only says "fix xxx" or "check xxx" in a new conversation.

1. Do not start with a full-repository scan.
2. Do not directly read `.env`, full `data/`, `logs/`, `pytest*/`, `tmp*/`, `*.sqlite`, `*.db`, full `collection_images`, `debug_*`, cookies, or browser profiles.
3. First read and follow:
   - `D:\ozon\AGENTS.md`
   - `D:\ozon\ozon-platform\AGENTS.md`
   - `D:\ozon\ozon-platform\TASK_BRIEF.md`
   - `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-current.md`
   - `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-hot.md`
4. If `TASK_BRIEF.md` does not match the current task, automatically run `D:\ozon\ozon-platform\tools\generate_task_brief.py` to generate a fresh `TASK_BRIEF.md`, then read it.
5. Before edits, list the files expected to be read and modified.
6. If the path is uncertain, evidence is insufficient, or `TASK_BRIEF.md` does not authorize the needed files, stop and request narrow authorization instead of widening scope.
7. At the end, write back to `ozon-current`, `ozon-hot`, and `session-capture`.
8. Final output must include read-file count, modified-file count, shell-command count, and whether forbidden directories were touched.
9. Real Ozon publish, price, stock, warehouse, account, or API write operations are forbidden by default unless the user explicitly authorizes them.

---

# AGENTS.md - ozon-platform local rules

## Mandatory Low-Usage KnowledgeHub Entry

- Every Ozon task must first generate `D:\ozon\ozon-platform\TASK_BRIEF.md` with `D:\ozon\ozon-platform\tools\generate_task_brief.py`, then read `TASK_BRIEF.md` before continuing.
- Do not default to full-repository scans. Start from `TASK_BRIEF.md`, routed KnowledgeHub pages, user-named files, and narrow validation commands only.
- Do not read forbidden paths: `.env`, `data/`, `logs/`, `pytest*/`, `tmp*/`, `*.sqlite`, `*.db`, `collection_images/`, `debug_*`, cookies, or browser profiles.
- Before edits, list the plan and expected files to read or modify.
- At the end, write back to `session-capture` / `ozon-hot` / `ozon-current`, or explicitly state whether write-back is needed and why.
- `.codexignore` is not a security boundary. Sensitive Ozon writes such as publish, price, stock, warehouse, account, or API writes still require script-level `dry-run`, permission gates, and human confirmation.

## Scope

Use these rules in addition to `D:\ozon\AGENTS.md`. If instructions conflict, the narrower safety rule wins.
