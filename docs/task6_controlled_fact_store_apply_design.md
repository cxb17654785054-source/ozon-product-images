# Task 6: 事实库受控写入层设计

## 目标

设计 weight_g 事实库受控写入层的安全边界和执行规范。
**不实现真实写入，只完成设计和安全边界确认。**

## 设计原则

### 1. 授权条件（进入真实本地事实写入必须满足）

**必须全部满足：**
1. `apply_plan_status == "apply_plan_ready"`
2. `planned_value` 存在且非空
3. `apply_allowed` 从 false 变为 true（需要显式授权）
4. `requires_explicit_local_db_write_authorization == true`
5. Operator 提供 explicit authorization（"回填 DB" 或同等明确指令）
6. `publish_recheck_remaining_blockers` 为空（或操作者明确接受部分阻塞）

**Product 54 附加条件：**
- `planned_value` 不能是 7g/7克/7 г（出粮量）
- 必须来自可信来源（structured_fields > sku_table > ocr_fact_decision）

### 2. 拒绝写入的情况（任何一项满足即拒绝）

**无条件拒绝：**
1. `apply_plan_status != "apply_plan_ready"`
2. `planned_value` 为 None 或空字符串
3. `planned_value` 包含 7g/7克/7 г（出粮量）
4. `apply_allowed` 仍为 false（未获得授权）
5. `requires_explicit_local_db_write_authorization` 为 false（没有可授权的计划）
6. 缺少 explicit operator authorization
7. `publish_gate_after_simulation.status == "blocked"` 且操作者未明确接受风险
8. `diagnosis.likely_missing_hop == "all_weight_candidates_rejected"`（所有候选被拒绝）

**Product 54 特定拒绝：**
1. 唯一重量证据是 7克（出粮量）
2. 来自非可信源（如 detail_ocr_text 且未通过验证）
3. OCR 决策标记为 not_product_weight_pattern

### 3. 审计字段（必须保存）

**写入前审计：**
```json
{
  "product_id": 54,
  "fact_name": "weight_g",
  "old_value": null,  // 或原值
  "new_value": "1500g",
  "source": "structured_fields",
  "source_confidence": 0.95,
  "apply_plan_id": "uuid",
  "authorization_timestamp": "2026-06-25T03:00:00Z",
  "authorized_by": "operator_name_or_session_id",
  "authorization_reason": "回填 DB",
  "diagnosis_summary": {...},
  "repair_preview_summary": {...},
  "publish_recheck_summary": {...}
}
```

**写入后审计：**
```json
{
  "product_id": 54,
  "fact_name": "weight_g",
  "write_status": "success" | "failed",
  "write_timestamp": "2026-06-25T03:00:05Z",
  "write_result": {...},
  "post_write_publish_gate_status": "pass" | "blocked",
  "post_write_publish_blockers": [],
  "safety_flags": {...}
}
```

### 4. 写入后自动复检

**必须执行：**
1. 重新运行 `diagnose_missing_weight_evidence`（验证写入成功）
2. 重新运行 `build_weight_fact_repair_preview`（应显示 cannot_repair_already_trusted）
3. 重新运行 `recheck_publish_gate_after_fact_apply_plan`（验证发布状态）
4. 生成新的 `build_weight_missing_resolution_report`（最终状态确认）

**复检失败处理：**
- 写入成功但复检失败：记录审计日志，通知操作者
- 写入失败：回滚（如支持），记录审计日志，不改变发布状态

### 5. 安全标志（写入后状态）

**写入前必须保持：**
```python
{
  "dry_run": True,  # 直到显式授权才变为 False
  "local_db_write_performed": False,
  "ozon_write_performed": False,
  "publish_attempted": False,
  "ai_api_called": False,
  "ocr_called": False
}
```

**写入后变为：**
```python
{
  "dry_run": False,  # 已授权并执行真实写入
  "local_db_write_performed": True,  # 本地事实库已写入
  "ozon_write_performed": False,  # 仍未触发 Ozon 写操作
  "publish_attempted": False,  # 仍未尝试发布
  "ai_api_called": False,  # 本次未调用 AI
  "ocr_called": False  # 本次未调用 OCR
}
```

**永不改变：**
- `ozon_write_performed` 永远为 false（Ozon 写操作需要单独授权）
- `publish_attempted` 永远为 false（发布需要单独授权）

### 6. Product 54 只有 7克的情况为什么不能写

**理由：**
1. **语义错误**：7克是出粮量（feeding_amount），不是产品重量
2. **业务规则**：产品重量必须包含包装、完整商品
3. **发布阻塞**：7克作为产品重量会触发 Ozon 禁售或退货
4. **诊断链明确拒绝**：diagnosis.rejected_weight_candidates 包含 `not_product_weight_pattern:feeding_amount`
5. **修复预览失败**：repair_preview.repair_preview_status = `cannot_repair_only_feeding_amounts_found`

**必须满足才能写入 Product 54：**
- 找到真实产品重量来源（包装、重量秤、产品页结构化字段）
- weight_g >= 100g（产品重量合理下限）
- 来自可信源（structured_fields > sku_table > ocr_fact_decision）

### 7. 可信重量但有其他发布阻塞时是否可以发布

**答案：否。**

**理由：**
1. **发布门限检查**：publish_gate 是 AND 逻辑，所有阻塞必须全部清除
2. **逐个解决原则**：重量、尺寸、材质等必须各自修复后才能发布
3. **授权独立性**：重量写入授权 ≠ 发布授权，两者需要分别授权
4. **安全边界**：避免部分修复导致意外发布

**正确流程：**
1. 写入重量（授权 A）
2. 复检显示 `remaining_publish_blockers` 包含 `dimensions_missing_or_untrusted`
3. 修复尺寸（授权 B）
4. 复检显示所有阻塞已清除
5. 授权发布（授权 C，独立于 A/B）

## 事实存储位置设计

### 目标位置

**优先级（从高到低）：**
1. **本地事实库 SQLite**（fact_store.db）
   - 表：`product_facts`
   - 字段：`product_id`, `fact_name`, `fact_value`, `source`, `confidence`, `updated_at`, `audit_log`
   - 原因：本地存储、快速查询、支持审计

2. **JSON 事实文件**（data/facts/product_54.json）
   - 结构：`{"weight_g": {"value": "1500g", "source": "structured_fields", "updated_at": "2026-06-25T03:00:05Z"}}`
   - 原因：简单、可版本控制、适合小规模

3. **内存事实缓存**（运行时）
   - 仅在单次会话有效，不支持持久化
   - 原因：临时测试、不作为正式存储

### 拒绝写入的位置

**明确不写入：**
1. Ozon 后台数据库（需要单独授权和连接）
2. 1688 源数据文件（只读）
3. OCR 中间结果文件（只读）
4. 临时 debug 文件（不作为正式存储）

## 执行流程设计

### Phase 1: 授权验证（dry-run 阶段）

1. 检查 `apply_plan_status == "apply_plan_ready"`
2. 检查 `planned_value` 存在且非空
3. 检查 `planned_value` 不是 7g/7克/7 г
4. 检查 `apply_allowed` 已从 false 变为 true
5. 检查 `requires_explicit_local_db_write_authorization == true`
6. 检查 Operator 提供明确授权
7. 检查 `publish_recheck_remaining_blockers` 为空或操作者接受风险

**任何检查失败 → 拒绝写入，记录审计日志**

### Phase 2: 事前审计

1. 记录旧值（如存在）
2. 记录新值和来源
3. 记录授权时间和操作者
4. 记录 diagnosis/preview/recheck 摘要
5. 生成审计 ID（UUID）

### Phase 3: 执行写入

1. 备份当前事实（如支持）
2. 写入新事实到目标位置
3. 验证写入成功（读取并比对）
4. 更新安全标志（`local_db_write_performed = True`）
5. 记录写入后审计

**写入失败 → 回滚（如支持），记录审计日志**

### Phase 4: 事后复检

1. 重新运行诊断链
2. 重新运行修复预览
3. 重新运行发布复检
4. 生成最终汇总报告

**复检失败 → 通知操作者，不改变发布状态**

### Phase 5: 更新发布门限

1. 如果所有阻塞已清除 → `publish_gate.status = "pass"`
2. 如果仍有阻塞 → `publish_gate.status = "blocked"`
3. **不触发发布**（需要单独授权）

## 安全边界总结

### 永远禁止

1. 7克作为产品重量写入
2. 无授权自动写入
3. 写入到 Ozon 后台数据库
4. 写入后自动发布
5. 写入到 1688 源文件
6. 跳过审计步骤
7. 跳过事后复检

### 必须要求

1. 显式授权（"回填 DB" 或同等明确指令）
2. 完整审计记录
3. 事后复检通过
4. 安全标志正确更新
5. 不改变 Ozon 写标志

## 下一步

本设计文档完成后，下一步可以是：
1. 实现授权验证工具（dry-run，验证是否满足写入条件）
2. 实现审计日志记录工具（dry-run，生成审计记录模板）
3. 实现事后复检编排工具（dry-run，模拟复检流程）

**任何真实写入实现都需要用户明确授权。**