# Goal Execution 2026-06-02

## 核心目标

把当前 Ozon 自动化运营系统推进到可落地的 guarded dry-run 状态。

目标任务清单：`docs\GOAL_TASKS_20260602.md`

当前 Active 任务：

```text
执行低评论护城河补采包的证据闭环：
基于 data/operator_acceptance/LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602/low_review_moat_refill_package.json
为 11 个候选补齐真实 Ozon /product/ 样本 JSON，
通过正式入口导入并运行 DB-only acceptance 复验。
```

## 安全边界

- 不绕 Ozon WAF。
- 不伪造评价量、评分或商品 URL。
- 不执行真实 Ozon 发布。
- 不执行改价。
- 不写库存。
- 不修改仓库。
- 库存仍由人工设置。

## 验收条件

每个候选必须满足：

- 至少 3 个唯一 Ozon `/product/` URL。
- `rating >= 4.0`。
- `review_count <= 1000`。
- 通过 `tools/persist_public_ozon_review_evidence.py` 正式入口导入。
- DB-only acceptance 复验必须明确输出 `ready_for_guarded_dry_run_count`。

目标通过条件：

```text
ready_for_guarded_dry_run_count > 0
```

## 当前候选

| product_id | keyword |
|---:|---|
| 5 | когтеточка |
| 7 | игрушка для собак |
| 8 | игрушка для собак |
| 3 | игрушка для кошек |
| 4 | поилка для собак |
| 12 | игрушка для кошек |
| 14 | игрушка для кошек |
| 11 | игрушка для кошек |
| 9 | игрушка для кошек |
| 13 | паровая щетка для кошек |
| 10 | игрушка кормушка для кошек |

## 执行命令

人工证据粘贴 dry-run 校验：

```powershell
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\fill_low_review_moat_refill_samples.py --input data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\pasted_low_review_samples.json
```

人工证据确认后写入样本文件：

```powershell
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\fill_low_review_moat_refill_samples.py --input data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\pasted_low_review_samples.json --write
```

只读校验：

```powershell
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\validate_low_review_moat_refill_samples.py --output data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\low_review_moat_refill_validation_report.json
```

导入并复验：

```powershell
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\import_low_review_moat_refill_samples.py --validation-output data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\low_review_moat_refill_validation_report.json --import-output data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\low_review_moat_refill_import_report.json --acceptance-output-dir data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_IMPORTED_20260602
```

DB-only acceptance 复验：

```powershell
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\run_operator_acceptance.py --output-dir data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_IMPORTED_20260602
```

## 当前阻断

2026-06-03 已换策略：公开评价/评分只作为风险信号，不再作为 guarded dry-run 的默认硬阻断。

当前 11 个样本文件仍包含占位 URL，补采包导入校验仍会阻断，因为该工具的职责是验证人工粘贴样本真实性：

```text
ready_for_import_count=0
blocked_count=11
ready_for_guarded_dry_run_count=0
```

该阻断仅适用于“人工补采包导入”链路，不再适用于 DB-only guarded dry-run 的总验收。

新的 DB-only acceptance 复验：

```text
output_dir=data\operator_acceptance\REVIEW_RISK_WARN_MODE_20260603
ready_for_guarded_dry_run_count=0
global_blockers=["no_operator_accepted_product"]
```

新的真实阻断不是缺评价证据，而是候选仍存在内容关键词对齐、价格带/利润、物流事实、属性、卖点、图片和合规等硬门槛失败。商品 `6` 仍因已知高评论护城河 `avg_review_count=51151 > max_average_review_count=1000` 被正确拒绝。

## 2026-06-02 新增执行辅助

- 新增 `tools/fill_low_review_moat_refill_samples.py`。
- 输入：人工整理的 `samples_by_product_id` JSON。
- 默认行为：dry-run，只用临时样本副本复用现有补采包校验，不写入文件。
- 写入行为：显式传 `--write` 后才覆盖对应 `product_*_public_review_samples.json`。
- 安全边界：不抓站、不绕 WAF、不写 DB、不执行真实发布、改价、库存或仓库写入。
- 验证：`$env:TMP='D:\ozon\tmp'; $env:TEMP='D:\ozon\tmp'; C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m pytest tests\test_low_review_moat_refill_package.py -q` 结果 `10 passed`。
- 相关验证：`$env:TMP='D:\ozon\tmp'; $env:TEMP='D:\ozon\tmp'; C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m pytest --capture=no tests\test_low_review_moat_refill_package.py tests\test_public_ozon_review_evidence.py tests\test_persist_public_ozon_review_evidence_tool.py -q` 结果 `17 passed`。
- 当前阻断复验：批量样本校验仍为 `ready_for_import_count=0`、`blocked_count=11`；DB-only acceptance `data\operator_acceptance\LANDING_STATUS_RECHECK_20260602_FILL_HELPER` 仍为 `ready_for_guarded_dry_run_count=0`、`global_blockers=["no_operator_accepted_product"]`。

## 2026-06-02 恢复执行检查点

- 新增人工证据粘贴模板：`data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\pasted_low_review_samples.json`。
- 模板覆盖 11 个候选，`samples_by_product_id` 当前均为空数组，属于明确无效状态，禁止当作真实证据。
- dry-run 复验：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\fill_low_review_moat_refill_samples.py --input data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\pasted_low_review_samples.json` 返回 `write_performed=false`、`ready_for_import_count=0`、`blocked_count=11`。
- 批量校验复验：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\validate_low_review_moat_refill_samples.py --output data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\low_review_moat_refill_validation_report.json` 返回 `ready_for_import_count=0`、`blocked_count=11`。
- 当前阻断仍正确：样本文件继续触发 `PUBLIC_REVIEW_URL_PLACEHOLDER` 与 `PUBLIC_REVIEW_SAMPLE_TOO_SMALL`；无真实低评论 Ozon `/product/` 样本时不得进入导入、guarded dry-run 或自动化上架。

## 2026-06-02 落地缺口报告

- 新增只读工具：`tools/build_low_review_landing_gap_report.py`。
- 输出文件：`data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\landing_gap_report.json`。
- 当前报告结论：`can_proceed_to_import=false`、`can_proceed_to_guarded_dry_run=false`。
- 缺真实证据商品：`3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14`。
- 阻断码：`PUBLIC_REVIEW_SAMPLE_TOO_SMALL`、`PUBLIC_REVIEW_URL_PLACEHOLDER`。
- 工具已落盘下一步命令：`dry_run_fill`、`write_fill`、`validate`、`import_and_recheck`。
- RED 验收：新增测试先因 `ModuleNotFoundError: No module named 'tools.build_low_review_landing_gap_report'` 失败。
- 复验：`$env:TMP='D:\ozon\tmp'; $env:TEMP='D:\ozon\tmp'; C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m pytest tests\test_low_review_moat_refill_package.py -q` 结果 `11 passed`。
- 编译检查：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m py_compile tools\build_low_review_landing_gap_report.py` 通过。
- 安全边界：报告工具只读输入并写本地报告，不写 DB、不执行真实发布、改价、库存或仓库写入。

## 2026-06-02 人工补采清单

- 新增只读工具：`tools/build_low_review_collection_brief.py`。
- 输出文件：
  - `data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\low_review_collection_brief.md`
  - `data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\low_review_collection_brief.json`
- 当前清单覆盖 11 个缺证据候选，逐项输出：
  - `product_id`
  - 俄文关键词
  - Ozon 搜索 URL
  - 样本文件路径
  - `required_samples=3`
  - `rating_min=4.0`
  - `review_count_max=1000`
- 安全边界：工具只读补采包和缺口报告，只写本地清单；不抓站、不写 DB、不执行真实发布、改价、库存或仓库写入。
- RED 验收：新增测试先因 `ModuleNotFoundError: No module named 'tools.build_low_review_collection_brief'` 失败。
- 复验：`$env:TMP='D:\ozon\tmp'; $env:TEMP='D:\ozon\tmp'; C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m pytest tests\test_low_review_moat_refill_package.py -q` 结果 `12 passed`。
- 编译检查：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m py_compile tools\build_low_review_collection_brief.py` 通过。
- 码点复核：首个关键词码点为 `0x43a 0x43e 0x433 0x442 0x435 0x442 0x43e 0x447 0x43a 0x430`，`CJK=false`。
- Active 不完成：该清单只让人工补证据更可执行，真实低评论 Ozon `/product/` 样本仍未补齐。

## 2026-06-02 工作台接入人工补采清单

- 新增只读接口：`GET /api/listing-preflight/candidate-queue/low-review-collection-brief/latest`。
- 接口读取：`data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\low_review_collection_brief.json`。
- `/selection/manual` 新增“人工补采清单”面板，展示每个缺证据候选的 Ozon 搜索 URL、样本文件路径和阈值。
- 安全边界：接口强制返回 `read_only=true`，并固定 `ozon_write_performed=false`、`price_write_performed=false`、`stock_write_performed=false`、`warehouse_write_performed=false`。
- RED 验收：API 首次返回 `404 == 200`；工作台静态测试首次因缺少 `low-review-collection-brief/latest` 端点失败。
- 复验：`$env:TMP='D:\ozon\tmp'; $env:TEMP='D:\ozon\tmp'; $env:NUMBA_DISABLE_JIT='1'; C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m pytest --capture=no tests\test_selection_manual_workbench.py tests\test_operator_acceptance.py tests\test_low_review_moat_refill_package.py -q` 结果 `27 passed`。
- 编译检查：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m py_compile app\routers\listing_preflight.py` 通过。
- 当前阻断仍正确：样本校验仍为 `ready_for_import_count=0`、`blocked_count=11`；DB-only acceptance `data\operator_acceptance\LANDING_STATUS_RECHECK_20260602_COLLECTION_BRIEF_API` 仍为 `ready_for_guarded_dry_run_count=0`、`global_blockers=["no_operator_accepted_product"]`。
