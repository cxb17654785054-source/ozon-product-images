# CLAUDE.md — ozon-platform 子项目规则

> 父规则文件：`D:\ozon\CLAUDE.md`（RIPER 工作流 + 12 条开发规则 + 安全铁律），本文件不重复，仅追加 ozon-platform 专属约束。

## 任务前必读（每次必须执行）
1. 先读 `D:\ozon\CLAUDE.md`
2. 先读 `D:\ozon\ozon-platform\docs\AI_HANDOFF_CURRENT.md`
3. 涉及项目背景、历史决策、已闭环事项时，**必须先通过 LLM Wiki MCP 查询**，不要凭对话记忆推断

## 已闭环事项（不要重复排查）
- Product 38 vision artifact —— 已确认闭环
- Image selector manual review v1 —— 已实现并验证通过

## 禁止事项（硬约束）
1. 不允许重新排查 Product 38 vision artifact
2. 不允许重新排查 image selector manual review v1
3. 不允许自动推进 LP-7 category/type —— 已封存，只能 manual review（人工复核）
4. 不允许真实 Ozon 发布、改价、库存、仓库、账号/API 写操作
5. 不允许读取 `.env`、tokens、cookies、browser profile、`chrome_cdp_profile`
6. 不允许全项目审计、DB dump、全表扫描
7. 不允许触发 OCR / vision / AI / provider 真实调用
8. 不允许 1688 批量采集

## 任务执行约束
- 每次任务只做一个目标，一个验收标准
- 不扩大范围：超出本次任务的发现，记录但不动手
- 改业务代码前必须有明确指令，验证型任务一律不改代码

## 任务输出模板（每次必填）
1. 改了什么文件（或：未改文件）
2. 跑了什么命令（或：未跑命令）
3. pass / fail
4. 有无越权风险（触碰禁止事项即视为越权）
