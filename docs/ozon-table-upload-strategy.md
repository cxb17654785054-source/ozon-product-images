# Ozon Table Upload Strategy

更新时间：2026-06-09

## 核心结论

LP-7 / `FM-004` / `игрушка_собак` 先走 Ozon Seller 后台 Online Table；官方 XLS 作为第二路径；后台复制商品只允许复制同商品族且已验证成功的狗玩具卡；Ozon API 写上架暂停，API 只保留只读查询价值。

## KnowledgeHub Prework

本轮执行前已按硬规则查询 KnowledgeHub / LLM Wiki：

- `wiki/projects/ozon/ozon.md`
- `wiki/projects/ozon/skills/lp7-category-type-blocker.md`
- `wiki/projects/ozon/skills/lp7-listing-readiness-check.md`
- `wiki/references/global-help-ozon-com-en-products-upload-upload-types-online-sheets-192d85f005.md`

采用的旧结论：

- `PLATFORM-7` 已创建真实 Ozon 卡，`product_id=4831438063`。
- Ozon import feedback 返回 `description_category_has_no_description_type`。
- `v3/product/list` 显示 `archived=true`。
- `description_category_id=17028968` / `type_id=95238` 是真实 import 否定证据，禁止复用。
- 当前商品族是 `FM-004` / `игрушка_собак`，品牌必须保持 `Нет бренда`。
- 旧的 API 写上架路径不能继续作为主路径。

## KnowledgeHub 强制流程

从 2026-06-09 起，最终日常运行由 Hermes 先查 KnowledgeHub / LLM Wiki，再执行；Codex 仅在建设和移交阶段遵守同一流程：

- 不知道上次做到哪、不确定当前 blocker、不确定安全边界。
- 涉及 LP-7 / PLATFORM-7 / FM-004 / `игрушка_собак`。
- 涉及 rejected pair `17028968/95238`。
- 涉及 Online Table、官方 XLS 模板、Seller 后台校验、模板字段不确定。
- 涉及 Ozon API、503、TLS、爬虫受阻、俄文乱码。
- 遇到失败、冲突或旧结论可能过期。

查询优先级：

1. 优先用 LLM Wiki MCP search / graph / read_file。
2. MCP 不可用时直接读取 `D:\KnowledgeHub\llm-wiki-project\wiki\projects\ozon\` 和 `D:\KnowledgeHub\llm-wiki-project\wiki\projects\ozon\skills\`。

Hermes 每次产出必须写清：

- 查了哪些 wiki 页面。
- 采用了哪些旧结论。
- 哪些旧结论过期、冲突或需要本地门禁或人工判断。

执行后，每个重要动作必须回写 KnowledgeHub：新发现、新 blocker、新模板、新失败原因、新决策、新安全边界和下一步动作。关键结论禁止只留在聊天里。

## 安全边界

本策略只允许本地草稿、只读查询和后台人工校验记录：

- 不真实发布。
- 不改价。
- 不改库存。
- 不改仓库。
- 不调用 Ozon API 写接口。
- 不上传最终商品。
- 不读取、打印、暴露 API key、cookie、localStorage、token。
- 后续任何真实写入必须重新让用户明确确认。

## 路线选择

### 1. Online Table 优先

选择 Online Table 作为 LP-7 第一优先路径。

依据：

- Ozon 官方 Online Tables 文档显示表格值会自动校验。
- `Type` 字段可从列表选择；无效值会在上传前显示错误。
- 可以查看 `With errors` / `Duplicates` 标签并在后台直接修正。
- 模板保持最新，适合 LP-7 当前这种 category/type blocker 的冷启动校验。
- Import history 可查看状态、错误并继续编辑。

限制：

- 点击 `Submit` 会送审，当前禁止。
- 价格等字段可能出现在表格里，本轮只允许人工确认，不允许程序写价。
- 后台页面动态字段必须由 Hermes 只读记录，本地程序不猜字段。

LP-7 操作边界：

- 进入 `Products -> Add products -> Via template`。
- 选择狗玩具相关类目，只做到表格校验和字段观察。
- 明确避开 `17028968/95238`。
- 不点击最终 `Submit`。

### 2. 官方 XLS 第二路径

官方 XLS 适合批量，但前提是拿到 LP-7 所属类目族的真实官方模板。

允许使用条件：

- 模板文件保存到 `data/ozon_templates/`。
- 记录模板文件名、sheet 名、必填列、字典列、示例值、图片列、类目/type 列。
- 本地门禁确认字段含义和安全边界后，本地适配器才能输出 XLS 行；真实上传仍需人工确认。

限制：

- 禁止造万能 XLS。
- 禁止根据旧 payload 猜列名。
- 模板不完整时，本地 adapter 必须返回 `official_template_missing`。

### 3. 复制商品只作辅助

复制商品不能作为 LP-7 主路径。

允许使用条件：

- 只能复制已验证成功、同商品族的狗玩具商品卡。
- 复制来源必须不是 archived/error 状态。
- 复制后仍要重新检查类目/type、必填字段、品牌、图片、价格、库存、仓库。

禁止：

- 不复制 `PLATFORM-7` 当前 archived 卡。
- 不通过复制复用 `17028968/95238`。

### 4. 后台手动创建只做探索

手动创建适合冷启动探索页面字段、必填项、动态校验错误和模板入口。

限制：

- 不保存会修改账号的设置。
- 不提交商品。
- 不改价格、库存、仓库。

### 5. API 只读保留价值

Ozon API 暂停写上架，但只读仍有价值：

- 查询商品是否 archived。
- 查询 import feedback。
- 查询 category tree 和属性元数据。
- 查询已有 offer 是否冲突。
- 对比后台校验结果与本地证据库。

禁止：

- `v3/product/import` 等写接口不再作为主路径。
- 不通过 API 修复 LP-7 真实卡。

## 本地模板适配器设计

已建立 `app/services/ozon_table_upload_adapter.py`，只服务 LP-7 狗玩具商品族。

输入：

- 本地商品事实包。
- 官方模板字段定义，结构为 `columns: [{header, source, required}]`。

输出：

- 官方模板 header 对应的本地行草稿。
- `manual_confirmation_fields`。
- 安全旗标。
- blockers。

硬规则：

- 只支持 `family_id=FM-004`。
- 只支持 `family_key=игрушка_собак`。
- 默认品牌为 `Нет бренда`。
- 命中 `17028968/95238` 立即阻断。
- 未提供官方模板时阻断，不猜列。
- 跳过 `price`、`stock`、`stocks`、`warehouse`、`warehouse_id` 来源字段。

## LP-7 样板

```yaml
family_id: FM-004
family_key: игрушка_собак
brand: Нет бренда
rejected_description_category_id: 17028968
rejected_type_id: 95238
rejected_error_code: description_category_has_no_description_type
route: online_table_first_then_official_xls
```

## Hermes 产物审核状态

截至 2026-06-08，Hermes 后台探索和模板字段表尚未提供真实证据，不能视为完成。

当前占位交付物：

- `data/research/ozon_upload_methods_hermes.md`
- `data/research/lp7_seller_backend_category_exploration_hermes.md`
- `data/research/lp7_xls_template_field_map_hermes.md`

这些文件只记录任务、边界和缺证据状态，不代表 Hermes 已完成后台探索。

## Hermes 审计门禁

已新增本地只读审计门禁：

- `app/services/ozon_hermes_artifact_audit.py`
- `tools/build_ozon_hermes_artifact_audit_report.py`
- `data/research/hermes_artifact_audit_report_read_only.json`

当前审计结果：

- `status=blocked`
- `generated_at=2026-06-08T09:54:56Z`
- `template_file_count=0`
- blockers：`hermes_backend_exploration_missing_evidence`、`official_xls_template_missing`、`backend_exploration_placeholder`、`seller_backend_page_path_missing`、`template_directory_empty`、`xls_template_placeholder`
- safety flags 全部为 `false`
- `secret_leak_detected=false`
- `read_only=true`

门禁要求：

- Hermes 后台探索必须提供真实 Seller 页面路径、字段、动态校验或截图说明。
- 官方 XLS 模板字段表必须对应 `data/ozon_templates/` 下的真实 `.xls/.xlsx/.xlsm` 文件。
- 任何把 `17028968/95238` 写成正向候选、推荐 pair 或 accepted pair 的产物一律阻断。
- 没有真实模板时，本地 adapter 继续返回 `official_template_missing`。

## Peirce/Hermes 最终回传

2026-06-08 追加复核：Peirce/Hermes agent `019ea67d-5f05-7ff2-8ba8-f8b80d3e4ef9` 最终回传只确认已读取 KnowledgeHub 页面和安全边界，未产出或修改任何文件。

可接受证据仍然为零：

- 没有真实 Online Table 页面路径。
- 没有 Seller 后台页面路径。
- 没有字段名、type/description type、必填字段观察。
- 没有动态校验或动态错误证据。
- 没有官方 XLS 模板下载证据。
- 没有 `data/ozon_templates/` 下的 LP-7 官方模板文件。

安全复核：

- 未触碰发布、价格、库存、仓库或最终上传。
- 未调用 Ozon 写接口。
- 未读取、打印或请求 API key、cookie、localStorage、token。
- 已明确避开 rejected pair `17028968/95238`。

Codex 判断：Peirce/Hermes 本轮回传不能验收为后台探索完成；当前状态继续保持 `blocked`。

## 2026-06-08 最新复核

Codex 按 KnowledgeHub 硬规则再次读取 `wiki/projects/ozon/ozon.md`、`wiki/projects/ozon/skills/lp7-category-type-blocker.md` 和 `wiki/projects/ozon/skills/ozon-table-upload-strategy.md` 后刷新审计报告。

最新结果：`data/research/hermes_artifact_audit_report_read_only.json` 的 `generated_at=2026-06-08T09:54:56Z`，`status=blocked`，`template_file_count=0`，blockers 未变化。`data/ozon_templates/` 仍为空，三份 Hermes 产物仍缺真实 Seller 后台路径、Online Table 字段、动态校验错误和官方 XLS 模板文件。

验证：

- `py -m pytest tests/test_ozon_hermes_artifact_audit.py tests/test_build_ozon_hermes_artifact_audit_report.py tests/test_ozon_table_upload_adapter.py tests/test_ozon_category_family_mapping.py -q -p no:cacheprovider --basetemp D:/ozon/tmp2/pytest-hermes-current-status` 返回 `17 passed`。
- `py -m py_compile app/services/ozon_hermes_artifact_audit.py tools/build_ozon_hermes_artifact_audit_report.py app/services/ozon_table_upload_adapter.py` 通过。

安全边界：未执行 Ozon 写接口、真实发布、改价、库存、仓库、批量写入或最终上传；未读取或暴露 API key、cookie、localStorage、token。

## 2026-06-09 Hermes-only Daily Dry-run Orchestrator

Codex 已把“每天由 Hermes 执行”的核心入口落成本地只读 dry-run 编排器：

- 入口：`tools/run_daily_ozon_workflow.py`
- 模式：只允许 `--mode dry-run`
- 验证命令：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\run_daily_ozon_workflow.py --mode dry-run --output-dir data\daily_ops\DIRECT_20260609 --run-id LP-7-20260603121221`
- 产物目录：`data\daily_ops\DIRECT_20260609`
- 汇总报告：`data\daily_ops\DIRECT_20260609\daily_ops_report.json`
- 本地表格草稿：`data\daily_ops\DIRECT_20260609\listing_drafts\lp7_table_upload_draft.json`

本次运行结果：

- `success=true`
- `mode=dry-run`
- `status=blocked`
- `read_only=true`
- `hermes_artifact_status=blocked`
- `evidence_intake_status=blocked`
- `listing_draft_status=blocked`

关键 blockers：

- `current_pair_rejected_by_ozon_import`
- `no_safe_candidate_from_official_metadata`
- `no_positive_family_pair`
- `hermes_backend_exploration_missing_evidence`
- `official_xls_template_missing`
- `seller_backend_page_path_missing`
- `visible_field_names_missing`
- `required_field_names_missing`
- `dynamic_validation_or_official_xls_evidence_missing`
- `candidate_pair_missing`
- `category_type_pair_rejected_by_ozon_import`

安全结果：

- `ozon_write_performed=false`
- `price_write_performed=false`
- `stock_write_performed=false`
- `warehouse_write_performed=false`
- `batch_write_performed=false`
- `final_upload_performed=false`
- `mapping_write_performed=false`

本地草稿保持表格上架安全边界：`brand=Нет бренда`，且剥离 price、stock、warehouse 相关字段。Rejected pair `17028968/95238` 仍然禁止复用。

验证：

- `C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m pytest tests\test_run_daily_ozon_workflow.py -q -p no:cacheprovider --basetemp D:\ozon\tmp2\pytest-daily-workflow-redgreen` 返回 `2 passed`。
- `C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m pytest tests\test_run_daily_ozon_workflow.py tests\test_ozon_hermes_artifact_audit.py tests\test_build_ozon_hermes_artifact_audit_report.py tests\test_ozon_table_upload_adapter.py tests\test_ozon_category_family_mapping.py tests\test_ozon_online_table_evidence_intake.py -q -p no:cacheprovider --basetemp D:\ozon\tmp2\pytest-daily-workflow-regression` 返回 `24 passed`。
- `C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m py_compile tools\run_daily_ozon_workflow.py` 通过。

Codex 判断：编排器已经能作为 Hermes 后续日常入口；当前不是代码阻断，而是缺真实 Online Table / 官方 XLS 证据。下一步必须补齐 Seller 后台页面路径、字段、动态校验或官方 LP-7/FM-004 XLS 模板后，再扩展字段 adapter。

## 2026-06-08 Current Audit Refresh

Codex wrote the latest post-network Browser blocker back to KnowledgeHub, then refreshed the Hermes artifact audit report:

- `data/research/hermes_artifact_audit_report_read_only.json`
- `generated_at=2026-06-08T14:17:01Z`
- `status=blocked`
- `template_file_count=0`
- `secret_leak_detected=false`
- blockers remain `hermes_backend_exploration_missing_evidence`, `official_xls_template_missing`, `backend_exploration_placeholder`, `seller_backend_page_path_missing`, `template_directory_empty`, and `xls_template_placeholder`
- all Ozon, price, stock, warehouse, batch, and final-upload write flags are `false`

Validation:

- `py -m pytest tests/test_ozon_hermes_artifact_audit.py tests/test_build_ozon_hermes_artifact_audit_report.py tests/test_ozon_table_upload_adapter.py tests/test_ozon_category_family_mapping.py -q -p no:cacheprovider --basetemp D:/ozon/tmp2/pytest-browser-plugin-current` returned `17 passed`.
- `py -m py_compile app/services/ozon_hermes_artifact_audit.py tools/build_ozon_hermes_artifact_audit_report.py app/services/ozon_table_upload_adapter.py` passed.

Decision unchanged: LP-7 still cannot proceed past Online Table / XLS evidence collection until controlled browser navigation works or a real official LP-7/FM-004 template is provided for local gate validation.

验证：`py tools\build_ozon_hermes_artifact_audit_report.py --output-path data\research\hermes_artifact_audit_report_read_only.json` 返回 `status=blocked`，`template_file_count=0`，安全写入标志全部为 `false`。

## 2026-06-08 Chrome 接入阻断

Codex 再次按 KnowledgeHub 硬规则读取 `wiki/projects/ozon/ozon.md`、`wiki/projects/ozon/skills/lp7-category-type-blocker.md` 和 `wiki/projects/ozon/skills/ozon-table-upload-strategy.md` 后，尝试连接现有 Chrome 会话以只读探索 Seller 后台。

探测证据：`data/research/lp7_seller_backend_access_probe_20260608.md`。

结果：

- Chrome 已安装。
- Codex Chrome Extension 已安装并启用。
- Native host manifest 正常。
- Chrome 当前未运行，因此无法接管已登录 Seller 后台页面。
- 未采集到 Online Table 页面路径、字段、动态校验错误或官方 XLS 模板。

安全边界：未执行 Ozon 写接口、真实发布、改价、库存、仓库、批量写入或最终上传；未读取或暴露 API key、cookie、localStorage、token。

新 blocker：`seller_backend_chrome_not_running`。用户需要先打开 Chrome 并登录 Ozon Seller，Codex 才能继续只读后台探索。

## 2026-06-08 插件重试

Codex 按 KnowledgeHub 硬规则再次复核后重试 Browser/Chrome 插件链路。

结果：

- Browser 插件可初始化，`browser.user.openTabs()` 和 `browser.tabs.new()` 接口可见。
- `browser.user.openTabs()` 可执行，最终返回 `0` 个用户 Chrome 标签页。
- 插件内部标签页可列出 `about:blank`。
- 打开 `https://seller.ozon.ru/app/products` 超时，URL 仍停在 `about:blank`。
- 打开 `https://example.com/` 也超时，URL 仍停在 `about:blank`。
- Chrome 自检脚本返回 `running=false`。
- Codex Chrome Extension 已安装并启用。
- Native host manifest 正常。

Codex 判断：插件现在不是完全坏，连接和列标签页能工作；但导航能力不可用，不能采集 Seller 后台页面证据。当前 blocker 细化为 `browser_plugin_navigation_timeout` + `seller_backend_chrome_not_running`。

安全边界：未执行 Ozon 写接口、真实发布、改价、库存、仓库、批量写入或最终上传；未读取或暴露 API key、cookie、localStorage、token。

验证：

- `py tools\build_ozon_hermes_artifact_audit_report.py --output-path data\research\hermes_artifact_audit_report_read_only.json` 返回 `status=blocked`，`generated_at=2026-06-08T10:53:29Z`，`template_file_count=0`，安全写入标志全部为 `false`。
- `py -m py_compile app\services\ozon_hermes_artifact_audit.py tools\build_ozon_hermes_artifact_audit_report.py app\services\ozon_table_upload_adapter.py` 通过。
- `py -m pytest tests\test_ozon_hermes_artifact_audit.py tests\test_build_ozon_hermes_artifact_audit_report.py tests\test_ozon_table_upload_adapter.py tests\test_ozon_category_family_mapping.py -q -p no:cacheprovider --basetemp D:\ozon\tmp2\pytest-browser-plugin-retry` 返回 `17 passed`。

## 下一步

1. Hermes 只读探索 Seller 后台 Online Table。
2. 记录 LP-7 狗玩具类目路径、字段、type/description type 选择和动态错误。
3. 如能下载官方 XLS，保存到 `data/ozon_templates/` 并整理字段表。
4. 本地证据 intake 门禁校验 Hermes 证据真实性和安全边界。
5. 过渡期由 Codex 扩展本地适配器；交付后由 Hermes 调用已验收工具生成草稿。
6. 只做后台校验闭环，不追求批量上架。

## 2026-06-08 插件修复后二次探测

Codex 按 KnowledgeHub 硬规则再次复核后重试 Browser 插件。

新增结果：

- Browser 插件初始化成功。
- 可用通道包括 Codex In-app Browser 和 Chrome/extension 通道。
- In-app Browser 能创建/列出自动化标签页，但打开 `https://example.com/` 15 秒超时，标签页停在 `about:blank`。
- extension 通道能看到用户浏览器标签页，包括 Ozon University 页面，说明扩展桥接已部分恢复。
- 本机当前有 `msedge` 进程和用户标签页；未观察到运行中的 `chrome` 进程。
- extension 通道能创建自动化标签页，但打开 `https://example.com/` 同样 15 秒超时，标签页停在 `about:blank`。
- `user.openTabs()` 返回的已有用户页只能列出，不能通过 `tabs.get()` 接管读取；自动化 API 只识别自己创建的 `about:blank` 标签页。

Codex 判断：插件不是完全不可用，桥接和标签页状态探测已经恢复；但自动化导航仍不可用，因此仍不能采集 Seller 后台 Online Table 字段、动态校验或官方 XLS 模板证据。当前 blocker 保持 `browser_plugin_navigation_timeout`，同时 Chrome 维度仍有 `seller_backend_chrome_not_running`。

安全边界：未执行 Ozon 写接口、真实发布、改价、库存、仓库、批量写入或最终上传；未读取或暴露 API key、cookie、localStorage、token。

验证：`py tools\build_ozon_hermes_artifact_audit_report.py --output-path data\research\hermes_artifact_audit_report_read_only.json` 返回 `status=blocked`，`template_file_count=0`，安全写入标志全部为 `false`。

## 2026-06-08 Hermes GitHub Research And xiaobo Retest

Hermes/Rawls 已产出插件公开资料研究报告：

- `data/research/browser_plugin_github_fix_research_hermes.md`

Codex 审核结论：

- 报告符合安全边界：未访问 Ozon Seller，未读 cookie/token/session，未改插件代码。
- 报告结论可采纳：当前问题属于 Browser/Chrome bridge runtime 问题；extension 和 native host 正常不等于导航可用。
- 未发现可直接应用的公开安全补丁；插件代码修改、helper binary 复制、registry/cache 手术都必须由 Codex 另行判断，不能让 Hermes 执行。

随后 Codex 按报告建议只测试 `metadata.profileName=xiaobo` 的 Chrome 通道，先打开 `https://example.com/`。结果 30 秒超时并重置 browser-control kernel，未返回 URL/title，因此没有继续打开 Seller 后台。

当前判断：

- 插件仍是“部分恢复”，不能用于采集 LP-7 Seller 后台字段、Online Table 动态校验或官方 XLS 模板。
- 当前 blocker 保持 `browser_plugin_navigation_timeout`，并且已在显式 `xiaobo` 通道复现。
- 在 public 页面测试稳定前，不允许用插件继续 Seller 后台探索。

安全边界：未执行 Ozon 写接口、真实发布、改价、库存、仓库、批量写入或最终上传；未读取或暴露 API key、cookie、localStorage、token。
