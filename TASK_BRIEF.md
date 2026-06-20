# Ozon Task Brief

- generated_at: 2026-06-20T03:36:19+00:00
- expires_at: 2026-06-20T15:36:19+00:00
- task: Product 38 Russian Description Quality Lift Sprint
- route: product 38 vision findings validator stale report
- confidence: high
- requires_refresh: true
- source_files: D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-current.md, D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-hot.md, D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-blocker-index.md
- allowed_paths: D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\*.md, D:\KnowledgeHub\llm-wiki-project\wiki\projects\ozon\error-book\*.md, D:\KnowledgeHub\llm-wiki-project\wiki\projects\ozon\skills\<one routed page>.md, D:\ozon\ozon-platform\docs\runbooks\codex-low-usage.md, Task-specific source files named by the user or the routed runbook.
- forbidden_paths: .env, .env.*, data/, logs/, tmp*/, pytest*/, *.db, *.sqlite, *.sqlite3, *.har, Chrome*/, User Data/, chrome_cdp_profile/, debug_*/, *.png, *.jpg, *.jpeg, *.webp, *.gif, todos.md, PROJECT_LANDING_PLAN.md
- validation_commands: py -3.14 -m py_compile D:\ozon\ozon-platform\tools\generate_task_brief.py ; py -3.14 D:\ozon\ozon-platform\tools\generate_task_brief.py --task "<task>" --output D:\ozon\ozon-platform\TASK_BRIEF.md

## Required Context Files

- D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-current.md
- D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-hot.md
- D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-blocker-index.md

## Required Runbooks

- D:\KnowledgeHub\llm-wiki-project\wiki\projects\ozon\error-book\product38-vision-findings-validator-stale.md

## Allowed Files

- D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\*.md
- D:\KnowledgeHub\llm-wiki-project\wiki\projects\ozon\error-book\*.md
- D:\KnowledgeHub\llm-wiki-project\wiki\projects\ozon\skills\<one routed page>.md
- D:\ozon\ozon-platform\docs\runbooks\codex-low-usage.md
- Task-specific source files named by the user or the routed runbook.

## Forbidden Paths And Actions

- .env
- .env.*
- data/
- logs/
- tmp*/
- pytest*/
- *.db
- *.sqlite
- *.sqlite3
- *.har
- Chrome*/
- User Data/
- chrome_cdp_profile/
- debug_*/
- *.png
- *.jpg
- *.jpeg
- *.webp
- *.gif
- todos.md
- PROJECT_LANDING_PLAN.md
- No real publish, price, stock, warehouse, account, cookie, token, or live backend writes.
- No API key values in wiki, logs, generated briefs, code, screenshots, or session captures.

## Validation Commands

```powershell
py -3.14 -m py_compile D:\ozon\ozon-platform\tools\generate_task_brief.py
py -3.14 D:\ozon\ozon-platform\tools\generate_task_brief.py --task "<task>" --output D:\ozon\ozon-platform\TASK_BRIEF.md
```

## Task-Specific Validation

- Treat stale validator findings as a report freshness problem first.
- Do not widen into 1688 detail/fact intake unless current local evidence names that path.

## Output Limit

- Report only changed files, commands run, exit status, and remaining blocker.
- Keep the final report under 1000 Chinese characters unless the user asks for detail.
