# Goal Tasks 2026-06-02

## 核心结论

当前 goal 是把 Ozon 自动化运营系统推进到可验证的 guarded dry-run；评价/评分证据已从默认硬阻断降级为风险信号，当前真正阻断是候选的内容关键词对齐、价格带/利润、物流事实、属性、图片和合规等上架硬门槛。

## 安全边界

- 不绕 Ozon WAF。
- 不伪造评分、评价量或商品 URL。
- 不执行真实发布。
- 不执行改价。
- 不写库存。
- 不修改仓库。
- 库存仍由人工设置。

## 可执行任务

### T1. 将评价证据降级为风险信号

- 状态：completed
- 输入：`data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\pasted_low_review_samples.json`
- 决策：真实公开评价样本不再是 guarded dry-run 的默认前置条件；缺评价/评分改为 warning/medium risk。
- 仍然阻断：已知高评论护城河，例如商品 `6` 的 `avg_review_count=51151 > 1000`。
- 验收证据：`tests\test_ozon_review_risk_scoring.py`、`tests\test_risk_score_scoring.py`、`tests\test_pre_listing_optimization.py`、`tests\test_operator_acceptance.py` 定向回归通过。

### T2. 修复下一批真实硬阻断候选

- 状态：active
- 输入：`data\operator_acceptance\REVIEW_RISK_WARN_MODE_20260603\operator_acceptance_report.json`
- 优先级：先修最接近 guarded dry-run 的商品 `7` 和 `8`。
- 主要阻断：`content_keyword_alignment`、`blue_ocean_content_difficulty_failed`、`risk_score_blue_ocean_failed`；商品 `8` 还缺完整俄文内容。
- 验收条件：至少 1 个真实候选 `ready_for_guarded_dry_run=true`，并且 dry-run 报告四类写入标记均为 false。

### T3. 可选人工评价抽样校验

- 状态：optional
- 命令：

```powershell
C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\fill_low_review_moat_refill_samples.py --input data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\pasted_low_review_samples.json
```

- 用途：只用于人工抽样校验选品模型，不作为 MVP guarded dry-run 硬门槛。

## 当前复验状态

- `output_dir=data\operator_acceptance\REVIEW_RISK_WARN_MODE_20260603`
- `ready_for_guarded_dry_run_count=0`
- `global_blockers=["no_operator_accepted_product"]`
- 评价证据缺口：已降级为 warning。
- 已知高评论壁垒：仍阻断商品 `6`。
- 当前 Active：修复商品 `7` / `8` 的俄文内容关键词对齐与内容完整性，争取至少 1 个候选进入 guarded dry-run。

结论：不再要求手动真实评价作为 MVP guarded dry-run 前置条件；当前 goal 已推进到 T2，下一步修复真实上架硬门槛。

## 2026-06-02 执行复验

- 目标任务文件存在性：`Test-Path docs\GOAL_TASKS_20260602.md` 返回 `True`。
- 编译检查：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe -m py_compile app\routers\listing_preflight.py tools\validate_low_review_moat_refill_samples.py tools\fill_low_review_moat_refill_samples.py tools\import_low_review_moat_refill_samples.py` 通过。
- 样本校验：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\validate_low_review_moat_refill_samples.py --output data\operator_acceptance\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602\low_review_moat_refill_validation_report.json` 返回 `ready_for_import_count=0`、`blocked_count=11`。
- DB-only acceptance：`C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe tools\run_operator_acceptance.py --output-dir data\operator_acceptance\GOAL_TASKS_RECHECK_20260602` 返回 `pass=false`、`ready_for_guarded_dry_run_count=0`、`global_blockers=["no_operator_accepted_product"]`。
- 安全结果：未执行真实发布、改价、库存或仓库写入。
