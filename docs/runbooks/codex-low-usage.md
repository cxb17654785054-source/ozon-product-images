# Codex Low Usage Runbook

## 为什么当前项目容易消耗 Codex 额度

`D:\ozon` 同时包含多个子项目、测试沙盒、运行态数据、调试产物、媒体文件和历史文档。若直接扫描根目录，Codex 会把大量无关文件拉入上下文，导致额度快速消耗。

主要高消耗来源：

- 多项目混放：`ozon-platform/`、`ozon-card-gen/`、`Projects/`、`1688_scraper/`、`upload_ai/`。
- 大量临时目录：`pytest*/`、`tmp*/`、`.pytest_cache/`。
- 运行态数据：`data/`、SQLite DB、日志、HAR、Chrome profile。
- 大型历史文档：`todos.md`、`PROJECT_LANDING_PLAN.md`。
- 高风险任务路径：AI、OCR、image generation、batch、scheduler、agent loop。

## 默认禁止扫描的目录和文件

默认排除：

- `.env`、`.env.*`、密钥证书文件。
- `data/`、`tmp*/`、`.tmp/`、`pytest*/`、`.pytest_cache/`。
- `logs/`、`debug_data/`、`debug_images/`、`debug_*/`。
- `*.db`、`*.sqlite`、`*.sqlite3`、`*.log`、`*.har`。
- `Chrome*/`、`User Data/`、`Preferences`、`chrome_cdp_profile/`。
- `*.png`、`*.jpg`、`*.jpeg`、`*.webp`、`*.gif`、`*.mp4`、压缩包。
- `todos.md`、`PROJECT_LANDING_PLAN.md`，除非任务明确要求读取片段。

## 每次使用 Codex 的低消耗规则

1. 每次只做一个目标。
2. 只看用户指定文件或目录。
3. 修改前先列计划和将读取/修改的文件清单。
4. 默认不读取 `.env`、DB、profile、日志、媒体、临时目录。
5. 输出控制在 1000 字以内，除非明确要求详细报告。
6. 只输出新增发现，不重复已有结论。
7. 验证优先使用 `Test-Path`、`rg`、单测或指定轻量命令。
8. 宽搜索超时后必须立即收窄范围。
9. 大任务只给计划，不直接执行。
10. API/AI/OCR/image/batch/scheduler 默认 dry-run。

## 推荐的短提示词模板

```text
只读分析：只看 <目录/文件>，排除 data/tmp/pytest*/DB/log/profile/image/debug_*，输出 500 字内。
```

```text
先不要改代码。列出完成这个任务需要读取和修改的文件清单，等待我确认。
```

```text
只搜索 <关键词>，仅返回路径和行号，不展开代码，不读 .env。
```

```text
做最小修复：只改 <文件>，只跑 <单个测试>，不要生成长报告。
```

```text
只输出相对上次的新发现，不重复已有结论，限制 800 字。
```

## 什么时候允许读取大文件

仅当满足任一条件：

- 用户明确指定文件和要找的关键词。
- 当前故障必须依赖该文件中的具体证据。
- 先用 `Select-String` / `rg` 定位片段，再读取命中附近上下文。

禁止为了“了解背景”全读大文件。

## 什么时候允许扫描全项目

仅当满足全部条件：

- 用户明确批准全项目扫描。
- 已给出排除清单。
- 已限定文件类型、关键词和最大输出。
- 不包含 `.env`、DB、profile、日志、媒体、临时目录。

## AI / OCR / image / batch / scheduler 任务的额度防护规则

- 默认 `--dry-run`。
- 必须设置 `--max-calls`、`--timeout-seconds`、`--rate-limit`。
- 批量任务必须支持断点续跑和幂等写入。
- scheduler/agent loop 默认禁止触发外部 LLM。
- 真实 API 调用必须先输出调用计划、预计调用次数和退出条件。
- 连续失败达到阈值必须熔断，不得无限重试。

## 默认安全开头

```text
本次任务请低消耗执行：只看我指定的文件或目录，不要全项目扫描，不要重复已有结论，默认排除 data/tmp/pytest*/DB/log/profile/image/debug_*，不要读取 .env 内容，输出控制在 1000 字以内。先列计划和将读取的文件清单，等待我确认后再执行。
```

## KnowledgeHub 入口顺序

Ozon 任务恢复或排障时，先读短入口，不要直接读大计划：

1. `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-current.md`
2. `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-hot.md`
3. `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-blocker-index.md`
4. 只读一个被路由到的 runbook 或 error-book 页面。

如果生成了 `TASK_BRIEF.md`，先检查 `expires_at`。过期简报只能当历史线索，不能当当前执行依据。

## Mandatory TASK_BRIEF Entry Rules

- 每次 Ozon 任务必须先运行 `D:\ozon\ozon-platform\tools\generate_task_brief.py` 生成 `TASK_BRIEF.md`，并读取 `TASK_BRIEF.md` 后再继续。
- No full-repository scans：不得默认全仓库扫描；只能读取 `TASK_BRIEF.md`、路由到的 KnowledgeHub 页面、用户点名文件和必要的轻量验证文件。
- forbidden paths：不得读取禁止目录或文件：`.env`、`data/`、`logs/`、`pytest*/`、`tmp*/`、`*.sqlite`、`*.db`、`collection_images/`、`debug_*`、cookies、browser profile。
- Before edits：修改前必须列出计划和预计读取文件；如果需要扩大范围，先说明新增路径和原因。
- 结束后必须写回 `session-capture` / `ozon-hot` / `ozon-current`，或至少明确说明本次是否需要写回以及不写回的原因。
- `.codexignore` 不是安全边界；真实发布、改价、库存、仓库、账号/API 写操作仍必须由脚本 `dry-run`、权限开关和 human confirmation（人工确认）兜底。

## 密钥与供应商配置

- 用户在聊天里贴出的 API key 一律视为已经暴露。
- 禁止把 key 写入 wiki、日志、任务简报、截图、代码或会话归档。
- 供应商配置只记录 provider、base URL、model、是否通过环境变量注入，不记录 secret value。
- 验证 provider 时必须限制调用次数，并在输出中打码。
