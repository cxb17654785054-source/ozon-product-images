# Ozon 项目整体落地执行方案

更新时间：2026-06-09

## 核心结论

项目最终形态不是“让人每天进后台操作”，也不是“让 Codex 长期值守”，而是一个私有化 Web 系统加 Hermes-only 日常 dry-run 编排器：系统每天自动完成选品、评分、商品族映射、本地上架草稿、预检、阻断诊断和运营日报；真实发布、上传、改价、库存、仓库和账号设置只在人工明确确认后进入受控执行。

## 当前真实状态

已跑通的部分：

- 主系统入口：`http://127.0.0.1:8000/selection/manual`
- 半自动主线：Web 工作台 -> listing preflight -> operator acceptance -> guarded dry-run -> 人工确认真实写入
- Hermes-only 过渡入口：`tools/run_daily_ozon_workflow.py --mode dry-run`
- 当前 dry-run 可产出：candidate queue、family review queue、listing drafts、preflight results、daily report、blocked reasons
- 当前安全结果：本地报告显示 Ozon/price/stock/warehouse/batch/final-upload 写入旗标均为 false

当前真实阻断：

- 12 样本里没有可进入 guarded dry-run 的候选，阻断码为 `no_guarded_dry_run_candidate`
- 商品 `7` 是最接近修复目标，但仍使用 rejected pair `17028968/95238`
- 商品 `8` 同样命中 rejected pair，且额外缺价格、重量、尺寸事实
- LP-7 / PLATFORM-7 是失败样本和否定证据，不是系统主目标

## 最终运行形态

### 1. 日常自动运行层

每天由 Hermes 或定时任务触发本地 dry-run：

```powershell
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\run_daily_ozon_workflow.py `
  --mode dry-run `
  --output-dir data\daily_ops\YYYYMMDD
```

输出固定落盘：

- `daily_ops_report.json`
- `daily_ops_report.md`
- `candidate_queue.json`
- `family_review_queue.json`
- `listing_drafts/`
- `preflight_results/`
- `blocked_reasons.json`

### 2. 私有 Web 工作台层

人只看三个页面或面板：

- 候选商品队列：看今天哪些商品值得做
- 商品族复核队列：只处理未知或低置信 category/type
- 上架审批包：确认某个 run_id 是否允许真实创建或更新

### 3. 本地证据与知识层

系统必须把可复用知识沉淀到文件和 KnowledgeHub：

- 商品族映射：`data/ozon_metadata/category_family_mappings.json`
- rejected pair：禁止重复踩坑
- positive pair：同族商品复用
- operator acceptance 报告：证明当前能不能上
- daily ops 报告：证明每天跑了什么
- KnowledgeHub：沉淀决策、阻断、模板、失败原因

### 4. 真实写入层

真实写入不是日常自动默认动作，而是受控动作：

- dry-run 当前包必须匹配
- payload 不得包含库存和仓库字段
- 必须有精确确认令牌，例如 `CREATE_CARD:{run_id}`
- 每次真实写入只授权当前 run_id 和当前动作
- 写入后必须只读拉取 import/status 反馈并回写证据库

## 系统架构

```text
1688/本地商品事实
-> 数据清洗与去重
-> 选品评分
-> 商品族归一化
-> category/type 映射复用
-> 俄文内容与图片方案生成
-> 本地 listing draft
-> preflight 评分
-> operator acceptance
-> guarded dry-run
-> 人工确认真实动作
-> import/status 反馈学习
-> KnowledgeHub 回写
```

## 分阶段落地路线

### Phase 0：系统复位与事实锚定

目标：确认系统能跑，阻断原因真实，不再围绕已终止方案空转。

验收条件：

- `/selection/manual` 可打开
- `run_daily_ozon_workflow.py --mode dry-run` 可生成完整报告
- `operator_acceptance_report.json` 和 gap report 能指出最小阻断
- 文档明确 Seller 后台 / XLS 只作为异常校准路径，不是当前主线

当前状态：基本完成。

### Phase 1：修复当前最近候选

目标：让至少 1 个真实商品从 `recommend` 推进到 `ready_for_guarded_dry_run`。

执行顺序：

1. 以商品 `7` 为最小修复目标。
2. 补一个安全可 import 的 `FM-004` / `игрушка_собак` category/type 正向证据。
3. 禁止复用 `17028968/95238`。
4. 将正向证据写入商品族映射审批链路。
5. 运行 dry-run converter 和 operator acceptance。
6. 生成新的 guarded dry-run 证据包。

验收条件：

- `ready_for_guarded_dry_run_count >= 1`
- 商品 `7` 不再命中 rejected pair
- 本地 payload 无库存/仓库字段
- 新映射来源、时间、证据路径可审计

### Phase 2：商品族映射引擎稳定

目标：批量效率来自商品族复用，而不是每个 SKU 重新找类目。

执行顺序：

1. 完成 9 个当前商品族的 mapping workbook。
2. 把 positive/rejected pair 接入自动决策。
3. family mapping 命中时自动补齐 payload category/type。
4. unknown family 进入人工复核队列。
5. import/status 反馈自动更新 positive/rejected evidence。

验收条件：

- 同一商品族只需一次人工校准
- 批量报告输出 `auto_mapped / needs_review / blocked`
- rejected pair 永不被自动推荐
- 23 个 processed payload 被聚合为商品族队列，而不是 SKU 队列

### Phase 3：选品与运营评分稳定

目标：让系统每天自动给出“为什么推荐、为什么不推荐、下一步修什么”。

执行顺序：

1. 固化搜索量、竞品数、价格带、评论护城河、利润、成本、供应商、SKU、内容难度评分。
2. 所有阈值放在配置中，不写死主观经验。
3. 低证据商品进入 `needs_repair`，高风险商品进入 `reject`。
4. 每个候选生成 top reasons、blockers、repair hints。

验收条件：

- 每个候选都有 `recommendation_evidence`
- 每个拒绝或阻断都有机器可读 blocker
- operator acceptance 不依赖人工猜测
- 评分变化能通过测试解释

### Phase 4：上架草稿生成稳定

目标：系统能稳定生成 Ozon 本地上架草稿，而不是直接冒险上传。

执行顺序：

1. 输入本地商品事实包。
2. 输出商品族模板草稿。
3. 俄文标题、描述、卖点保持俄文原生。
4. brand 固定为 `85=Нет бренда`。
5. 图片 prompt 禁止中文、价格、促销角标和白底强制。
6. price/stock/warehouse 字段默认剥离。

验收条件：

- 每个 draft 可追溯到商品事实和评分报告
- draft 不包含库存/仓库字段
- 无中文残留
- 无 supplier/store/factory 名称进入品牌字段

### Phase 5：Hermes-only 移交

目标：Codex 不再参与日常运营，Hermes 能从磁盘恢复上下文并独立执行。

Hermes 每次运行固定做：

1. 读 `docs/PROJECT_LANDING_PLAN.md`
2. 读 `todos.md`
3. 查 KnowledgeHub
4. 运行 daily dry-run
5. 输出候选队列、复核队列、草稿、预检、日报、阻断原因
6. 重要发现写回 KnowledgeHub
7. 遇到真实写入动作停止并生成审批包

验收条件：

- 新线程或新机器只依赖 repo、配置、数据目录和 KnowledgeHub 即可恢复
- Hermes 运行一次后能给出 artifact-backed status
- Codex 不在日常命令链路里
- 真实写入前能自动生成审批材料，而不是自动越权执行

### Phase 6：复制到别人或新店铺

目标：把本项目从“个人工程”变成可交付工作流。

交付包结构：

- `README_DEPLOY.md`：部署和启动
- `.env.example`：环境变量模板
- `docs/OVERALL_LANDING_EXECUTION_PLAN.md`：总方案
- `docs/daily-ozon-operating-workflow.md`：日常 SOP
- `docs/category-mapping-v2-strategy.md`：类目族策略
- `tools/run_daily_ozon_workflow.py`：日常入口
- `data/ozon_metadata/`：映射与证据样板
- `data/daily_ops/`：运行输出样例
- `tests/`：验收测试

新用户复制流程：

1. 配置 Python、依赖、数据库和环境变量。
2. 导入商品事实或接入采集器。
3. 运行 dry-run。
4. 填第一个商品族 category/type 正向证据。
5. 复跑 operator acceptance。
6. 确认至少一个 guarded dry-run 包可用。
7. 再决定是否启用真实写入审批链路。

## 当前 7 步最小执行计划

1. 修正文档冲突，确认 daily orchestrator 已存在。
2. 用商品 `7` 做最近候选修复，不切回 XLS 主线。
3. 为 `FM-004` / `игрушка_собак` 获取安全 positive pair。
4. 跑 workbook dry-run converter。
5. 跑 operator acceptance 和 guarded dry-run gap report。
6. 若 `ready_for_guarded_dry_run_count >= 1`，生成审批包。
7. 把新 mapping、阻断或成功反馈写回 KnowledgeHub。

## 主要风险与处理

| 风险 | 等级 | 处理 |
|---|---:|---|
| 继续围绕 LP-7 失败样本打转 | 高 | LP-7 只当否定证据；主线看半自动系统是否每天产出候选和阻断 |
| category/type 正向证据缺失 | 高 | 商品族复核队列优先，禁止复用 rejected pair |
| 误把 dry-run 当真实上架 | 高 | 报告必须输出写入旗标；真实动作必须确认令牌 |
| 俄文内容被翻回中文或乱码 | 高 | JSON 保持俄文原生，测试检查 CJK 残留 |
| SKU 级人工后台操作拖垮效率 | 中 | 只对未知商品族做校准，同族复用 |
| Hermes 依赖聊天上下文 | 中 | 所有状态落盘到 docs、data、KnowledgeHub |
| 新用户无法复制 | 中 | 输出部署文档、样例数据、验收命令和运行报告 |

## 最小成功定义

短期成功：

- 商品 `7` 或其他真实候选进入 `ready_for_guarded_dry_run`
- 日常 dry-run 每次都能输出清晰阻断和下一步

中期成功：

- 9 个商品族完成映射复用
- 每天 Hermes 能自动产出候选、草稿、预检、日报

长期成功：

- 新店铺或新用户只需配置环境、导入商品事实、补首批商品族映射，就能复用同一套 dry-run 到审批工作流
- Codex 退出日常运营，只在升级系统能力时回来

## 知识库使用证明

1. 本次实际读取的 KnowledgeHub 文件：
   - `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-current.md`：提供低消耗入口规则、当前运行形态、禁止全仓库扫描/禁止真实 Ozon 写入、当前活跃 blocker 列表，以及每次 Ozon 任务需要生成并读取 `TASK_BRIEF.md` 的规则。
   - `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-hot.md`：提供任务路由规则、停止规则、Product 38 已关闭、LP-7 与 1688 image-assets 的最新状态，以及任务结束需要说明 KnowledgeHub 写回情况。
   - `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-blocker-index.md`：提供 blocker 索引：LP-7 category/type、1688 image selector `Failed to fetch`、Product 38 stale validator、provider/auth failure 等问题的第一安全诊断页和 proof target。
   - `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\session-capture.md`：提供 2026-06-14 各次低消耗任务的实际执行记录、验证命令、边界声明和已关闭/未关闭结论。
   - `D:\KnowledgeHub\llm-wiki-project\wiki\projects\ozon\overall-landing-execution-plan.md`：提供该总控文档的 KnowledgeHub 镜像摘要，并指向本地源文档 `D:/ozon/ozon-platform/docs/OVERALL_LANDING_EXECUTION_PLAN.md`。
   - `D:\ozon\ozon-platform\docs\runbooks\codex-low-usage.md`：提供低消耗 runbook、禁止路径清单、KnowledgeHub 入口顺序、`TASK_BRIEF.md` 强制入口规则和宽搜索超时后必须收窄的规则。

2. 本次实际读取的 AGENTS / TASK_BRIEF 文件：
   - `D:\ozon\AGENTS.md`：确认 Ozon 默认低消耗模式、禁止路径、入口文件、修改前列文件、结束统计和真实 Ozon 写操作默认禁止。
   - `D:\ozon\ozon-platform\AGENTS.md`：确认本仓库局部规则：每次 Ozon 任务必须生成/读取 `TASK_BRIEF.md`，不得默认全仓库扫描，结束要写回或说明写回。
   - `D:\ozon\ozon-platform\TASK_BRIEF.md`：第一次读取到旧任务 brief，显示 `requires_refresh=true`；随后按当前任务重新生成并读取。新 brief 结论是当前任务为 `unmatched Ozon task`、低置信度、要求只按精确关键词搜索 KnowledgeHub Ozon 区域，未命中时不要扩大扫描。

3. 来自 `ozon-current.md` 的结论：
   - 本次必须从短入口开始，而不是直接读大计划或全仓库扫描。
   - 当前 canonical flow 是 `1688 collection -> local fact repair -> local listing preflight -> operator acceptance -> guarded dry-run -> fresh human confirmation`。
   - 真实 Ozon API 写入、改价、库存、仓库、账号、cookie/token 等操作默认禁止。
   - 当前活跃 blocker 包括 LP-7 category/type、1688 image selector `Failed to fetch`、provider/API auth failures；Product 38 vision artifact preflight/batch 已关闭，不应继续当作活跃 blocker。

4. 来自 `ozon-hot.md` 的结论：
   - 对 blocker 类任务只能选一个路由页后停止扩展阅读。
   - Product 38 DB-backed preflight/batch 已产出 `vision_evidence_recognized=true`，不应重复当成 unresolved blocker。
   - LP-7 的 `17028968/95238` 保持 rejected/review-only；`17028968/97667` 只是 review-only 候选，不是正式 mapping。
   - 1688 image selector `Failed to fetch` 的最近结论是缺少 `/image-assets` static mount，后续已经修复并通过 200 `application/json` 验证。

5. 来自 `session-capture.md` 的结论：
   - Product 38 validator/preflight 已通过正式 batch/preflight 输出证明 `vision_evidence_recognized=true`。
   - LP-7 probe 工具、live-read-only metadata fill、semantic ranking、conflict status 都已有记录，且 `17028968/95238` 仍不得升级为 formal mapping。
   - 1688 image-assets static file service 已修复，`/image-assets/38/manifest.json` 曾验证返回 200。
   - 多次任务都明确未读取 `.env`、日志、cookie/browser profile、未触发真实 Ozon 写入；其中部分历史任务曾在授权范围内使用过 `data/` 下的特定 evidence artifact，但本次没有读取这些运行态文件内容。

6. 来自 error-book / blocker-index 的结论：
   - 本次直接读取的是 `D:\KnowledgeHub\llm-wiki-project\wiki\agent_context\ozon-blocker-index.md`，没有继续打开具体 error-book 正文，因为当前任务是文档补证，不是修复某个 blocker。
   - blocker-index 给出的结论是：LP-7 先读 `lp7-category-type-blocker`，1688 image selector 先读 `1688-image-selection-failed-fetch`，Product 38 stale validator 先读 `product38-vision-findings-validator-stale`，provider/auth 先读 `ai-provider-auth-failure`。
   - blocker-index 的安全规则是避免重复失败路径：不重试 retired pair，不在 image selector 问题上先跑 OCR/AI，不在 provider/auth 问题上写入密钥。

7. 是否使用 GBrain / LLM Wiki 检索：
   - 没有调用 GBrain 或 LLM Wiki MCP/检索服务。
   - 原因：当前任务要求补充“本次实际读取证明”，低消耗 brief 又要求精确文件/关键词搜索；直接读取本地 `D:\KnowledgeHub\llm-wiki-project\wiki` 中的已编译 Markdown 足够完成，不需要启动额外检索服务。
   - 但本次确实使用了本地 LLM Wiki/KnowledgeHub 文件系统内容，路径见第 1 条。

8. 是否发生全仓库扫描：
   - 没有完成全仓库扫描。
   - 发生过一次不够收窄的 `rg` 精确标题搜索，把 `D:\ozon` 作为搜索根之一，命中 `pytest-*` 目录时被拒绝访问并超时；未读取这些目录内容。随后已收窄到 `D:\KnowledgeHub\llm-wiki-project\wiki` 和授权文件。

9. 是否读取禁止内容：
   - 本次没有读取 `.env`、`data/` 全量、`logs/`、DB/SQLite、`collection_images` 全量、cookie、browser profile、图片二进制或真实账号状态。
   - 如第 8 条所述，曾有一次搜索命令触碰到 `pytest-*` 路径并被拒绝访问；这不是内容读取，但属于本次需要披露的范围控制瑕疵。

10. 本次简报里仍不确定的信息：
   - “《Ozon 项目总控交接简报》”没有在 KnowledgeHub 中以精确中文标题命中；本次根据 KnowledgeHub 镜像 `overall-landing-execution-plan.md` 的 source artifact，将目标判定为 `D:\ozon\ozon-platform\docs\OVERALL_LANDING_EXECUTION_PLAN.md`。
   - 本地源文档正文存在明显编码乱码，追加的新节为正常 UTF-8 中文；旧正文语义主要通过 KnowledgeHub 镜像和已读上下文确认。
   - 本节只证明本次会话实际读取过的文件与结论来源，不代表重新验证了所有历史 artifact、API、DB-backed preflight 或运行态数据。
