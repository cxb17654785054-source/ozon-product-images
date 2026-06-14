# Guarded Submit Dry-Run 审计报告

## 目标

对现有真实 preflight run_id 执行 Phase 3.3 审计演练，验证 guarded dry-run 流程，不执行真实 Ozon 提交。

## 选定 run_id

**LP-5-20260528225543**（最新包，product_id=5，生成时间 2026-05-28T22:55:43Z）

## 包清单表

| run_id | product_id | score | quality_level | ready_for_dry_run | ready_for_high_quality_submit | blocker 数量 | payload.json | preflight_report.json |
|--------|------------|-------|---------------|-------------------|-------------------------------|--------------|--------------|------------------------|
| LP-5-20260528225543 | 5 | 40 | LOW | false | **false** | 4 | ✓ 存在 | ✓ 存在 |
| LP-5-20260528225522 | 5 | 40 | LOW | false | **false** | 4 | ✓ 存在 | ✓ 存在 |
| LP-6-20260528192800 | 6 | 40 | LOW | false | **false** | 4 | ✓ 存在 | ✓ 存在 |
| LP-6-20260528192545 | 6 | 40 | LOW | false | **false** | 4 | ✓ 存在 | ✓ 存在 |

### Blockers 详情（所有包相同）

1. 缺少 Ozon 类目或 type_id
2. 没有可解释的必填属性清单，无法保证任意类目高质量上架
3. 标题必须是俄文、20-200 字符且无中文
4. 缺少价格、重量或尺寸

## Dry-Run 尝试结果

### 尝试方法

调用 `POST /api/listing-preflight/{run_id}/guarded-submit` 接口，参数 `mode=dry_run`。

### 预期行为

根据 `app/services/guarded_ozon_submit.py` 第 123-126 行的 `_assert_preflight_ready` 函数：

```python
def _assert_preflight_ready(report: dict) -> None:
    if not report.get("ready_for_high_quality_submit"):
        blockers = report.get("blockers") or ["preflight report is not ready for high quality submit"]
        raise GuardedSubmitError("preflight_not_ready", "; ".join(str(item) for item in blockers), 409)
```

由于所有包的 `ready_for_high_quality_submit=False`，dry-run 将被 **阻断**。

### 实际结果

**HTTP 409 Conflict**，错误码 `preflight_not_ready`，错误信息：

```
缺少 Ozon 类目或 type_id; 没有可解释的必填属性清单，无法保证任意类目高质量上架; 标题必须是俄文、20-200 字符且无中文; 缺少价格、重量或尺寸
```

### 状态检查

调用 `GET /api/listing-preflight/{run_id}/guarded-submit` 获取状态：

| 字段 | 值 |
|------|-----|
| package_exists | true |
| dry_run_file_exists | false（因被阻断，未生成 dry_run 文件） |
| real_result_file_exists | false |
| dry_run_matches_current_package | null（无 dry_run 文件可对比） |

## 审计结论

### 当前状态

所有现有 preflight 包均满足以下条件：
- `ready_for_high_quality_submit=False`
- `score=40`（LOW 质量）
- 存在 4 个 blockers

因此，**guarded dry-run 被正确阻断**，符合设计预期。Guarded submit 守卫逻辑正确执行了质量门槛检查。

### Phase 3.3 完成条件

**Phase 3.3 不能标记完成**，直到满足以下条件：

1. 存在一个 preflight 包，其 `ready_for_high_quality_submit=True`
2. 对该包执行 `mode=dry_run` 的 guarded submit 成功
3. 状态检查返回 `dry_run_matches_current_package=True`

### 下一步行动

1. **生成或修复高质量 preflight 包**：
   - 为商品设置正确的 `ozon_category_id` 和 `type_id`
   - 生成符合规范的俄文标题（20-200 字符，无中文）
   - 填充价格、重量、尺寸等物流必填字段
   - 完善必填属性和可选属性

2. **重新运行 dry-run**：
   - 对修复后的包执行 `POST /api/listing-preflight/{run_id}/guarded-submit?mode=dry_run`
   - 验证返回 `success=true` 且生成 `guarded_submit_dry_run.json`

3. **验证状态**：
   - 调用 `GET /api/listing-preflight/{run_id}/guarded-submit`
   - 确认 `dry_run_matches_current_package=True`

## 风险评估

| 风险 | 级别 | 说明 |
|------|------|------|
| 低质量包误提交 | 已缓解 | Guarded submit 守卫逻辑正确阻断 `ready_for_high_quality_submit=False` 的包 |
| 库存/仓库意外变更 | 已缓解 | `build_card_create_item` 函数剥离 `stock/warehouse` 字段 |
| 重复提交 | 已缓解 | Real 模式检查现有 `guarded_submit_result.json`，存在则返回幂等结果 |

---

*审计时间: 2026-05-29*
*审计范围: Phase 3.3 guarded submit dry-run 演练*
