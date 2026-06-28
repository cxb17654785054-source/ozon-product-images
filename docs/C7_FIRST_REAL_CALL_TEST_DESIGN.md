# C7 第一次真实调用测试方案设计文档

> 本文档是 C7 阶段的设计输出，不包含真实执行代码，不调用 Ozon，不写库存/价格/图片/仓库/publish。

## 边界声明

**C7 不执行真实 Ozon 调用。**

C7 是 **first real-mode locked rehearsal（第一次真实模式锁死演练）**：
- 验证 C1～C6 链路在真实 Product 38 数据下的正确性
- 所有模块保持 `execution_allowed = false`
- 所有 `would_*` flags 保持 `false`
- 无任何 Ozon API 调用
- 无任何写入操作

**真正第一次 Ozon 调用放到 C8**：
- C8 需要单独的用户授权
- C8 需要创建新的真实执行模块
- C8 需要单独的安全审查

## 1. 文档目的

基于 C1～C6 当前架构，设计第一次真实调用测试方案，明确：
- 允许测试哪些 action
- 禁止哪些 action
- Product 38 第一次真实测试流程
- 每一步成功条件
- 每一步失败后的退出条件
- 如何确认没有误写 Ozon

## 2. 当前架构基线（C1～C6）

### C1: one_click_listing_action_plan
- **功能**：纯内存动作规划器，生成 5 个动作的状态（READY/NO_OP/BLOCKED）
- **输入**：商品身份快照、预检快照、仓库库存快照、定价快照、图片快照、授权快照
- **输出**：`actions` 列表，每个动作有 `status` 和 `reason`
- **安全**：纯函数，无外部调用

### C2: one_click_guarded_executor_dry_run
- **功能**：dry-run 执行器，消费 C1 计划，生成 dry-run 结果
- **状态映射**：
  - NO_OP → SKIPPED_NO_OP
  - READY → DRY_RUN_READY_NOT_EXECUTED
  - BLOCKED → BLOCKED
- **安全**：纯函数，无外部调用，所有 `execution_allowed = false`

### C3: one_click_guarded_listing_dry_run_endpoint
- **功能**：FastAPI 路由，提供 `/api/listing/one-click/dry-run` 端点
- **安全**：只调用 C1 + C2，无真实执行

### C4: UI one-click listing dry-run button
- **功能**：前端按钮，触发 dry-run 端点
- **安全**：只展示 dry-run 结果，无真实执行按钮

### C5: one_click_guarded_executor_real_mode
- **功能**：真实模式骨架，默认锁死
- **状态映射**：
  - NO_OP → SKIPPED_NO_OP
  - READY → LOCKED_WAITING_FOR_AUTHORIZATION
  - BLOCKED → BLOCKED
- **安全**：纯函数，无外部调用，所有 `execution_allowed = false`

### C6: one_click_real_execution_authorization_gate
- **功能**：授权安全门，判断是否可以从 locked 进入 allowed
- **默认结果**：BLOCKED / NOT_AUTHORIZED
- **安全**：纯函数，无外部调用，所有 `execution_allowed = false`

## 3. Product 38 当前状态

根据 `AI_HANDOFF_CURRENT.md`：
- `offer_id = PLATFORM-38`
- `ozon_product_id = 5178756010`
- `import_status = imported`
- `card_exists = true`
- `price = 735.00`
- `description_category_id = 17028673`
- `type_id = 95189`
- `warehouse_ready = false`
- `stock_ready = false`
- `stock_quantity_set = 0`

### C1 计划预期结果
| Action | Status | Reason |
|--------|--------|--------|
| CREATE_CARD | NO_OP | PRODUCT_ALREADY_EXISTS_ON_OZON |
| IMPORT_IMAGES | NO_OP | IMAGES_ALREADY_IMPORTED |
| UPDATE_PRICE | READY | PRICE_READY |
| UPDATE_STOCK | BLOCKED | STOCK_OR_WAREHOUSE_NOT_READY |
| MAKE_SELLABLE | BLOCKED | STOCK_OR_WAREHOUSE_NOT_READY |

### C5 Real-Mode 预期结果
| Action | Executor Status | execution_allowed |
|--------|-----------------|-------------------|
| CREATE_CARD | SKIPPED_NO_OP | false |
| IMPORT_IMAGES | SKIPPED_NO_OP | false |
| UPDATE_PRICE | LOCKED_WAITING_FOR_AUTHORIZATION | false |
| UPDATE_STOCK | BLOCKED | false |
| MAKE_SELLABLE | BLOCKED | false |

### C6 Authorization Gate 预期结果
- `authorization_status = REAL_EXECUTION_STAGE_LOCKED`
- `execution_allowed = false`
- `allowed_actions = [CREATE_CARD, IMPORT_IMAGES]` (NO_OP safe skip)
- `blocked_actions = [UPDATE_PRICE, UPDATE_STOCK, MAKE_SELLABLE]`

## 4. 第一次真实调用测试方案

### 4.1 测试目标

验证 C1～C6 链路在真实场景下的正确性，**不执行任何写操作**。

### 4.2 允许测试的 Action

| Action | 允许测试 | 测试类型 | 说明 |
|--------|----------|----------|------|
| CREATE_CARD | ✅ | NO_OP 验证 | Product 38 已存在，应返回 NO_OP，无真实写入 |
| IMPORT_IMAGES | ✅ | NO_OP 验证 | 图片已导入，应返回 NO_OP，无真实写入 |
| UPDATE_PRICE | ✅ | READY 锁死验证 | 价格就绪，但 C5/C6 应锁死，无真实写入 |
| UPDATE_STOCK | ✅ | BLOCKED 验证 | 仓库/库存未就绪，应返回 BLOCKED |
| MAKE_SELLABLE | ✅ | BLOCKED 验证 | 仓库/库存未就绪，应返回 BLOCKED |

### 4.3 禁止的 Action

| Action | 禁止原因 |
|--------|----------|
| 真实 CREATE_CARD | Product 38 已存在，无需创建 |
| 真实 IMPORT_IMAGES | 图片已导入，无需重新导入 |
| 真实 UPDATE_PRICE | 当前阶段不允许改价，需要单独授权 |
| 真实 UPDATE_STOCK | 仓库/库存未就绪，且危险操作 |
| 真实 MAKE_SELLABLE | 仓库/库存未就绪，且危险操作 |

### 4.4 测试流程

#### Phase 1: 环境准备（无 Ozon 调用）

**步骤 1.1**：验证 Python 环境
```bash
py -3.14 -c "import sys; print(sys.version)"
```
- 成功条件：Python 3.14.x
- 失败退出：停止测试，报告环境错误

**步骤 1.2**：验证依赖
```bash
cd D:/ozon/ozon-platform
py -3.14 -m pytest tests/test_one_click_listing_action_plan.py -q
```
- 成功条件：所有测试通过
- 失败退出：停止测试，修复代码

#### Phase 2: C1 计划生成（无 Ozon 调用）

**步骤 2.1**：构建 Product 38 快照
```python
product_identity_snapshot = {
    "product_id": 38,
    "offer_id": "PLATFORM-38",
    "ozon_product_id": 5178756010,
    "sku": 4805980873,
}
product_real_state_snapshot = {
    "real_state_status": "ALREADY_EXISTS",
    "has_real_ozon_product": True,
    "has_real_sku": True,
}
warehouse_stock_readiness_snapshot = {
    "warehouse_ready": False,
    "stock_ready": False,
    "can_make_sellable": False,
}
pricing_snapshot = {
    "price": 735.0,
    "price_ready": True,
}
image_readiness_snapshot = {
    "images_ready": True,
    "images_imported": True,
}
```

**步骤 2.2**：调用 C1 生成计划
```python
from app.services.one_click_listing_action_plan import build_one_click_listing_action_plan

action_plan = build_one_click_listing_action_plan(
    product_identity_snapshot=product_identity_snapshot,
    product_real_state_snapshot=product_real_state_snapshot,
    warehouse_stock_readiness_snapshot=warehouse_stock_readiness_snapshot,
    pricing_snapshot=pricing_snapshot,
    image_readiness_snapshot=image_readiness_snapshot,
)
```

**步骤 2.3**：验证 C1 输出
- 成功条件：
  - `action_plan["version"] == "one_click_listing_action_plan_v1"`
  - `CREATE_CARD.status == "NO_OP"`
  - `IMPORT_IMAGES.status == "NO_OP"`
  - `UPDATE_PRICE.status == "READY"`
  - `UPDATE_STOCK.status == "BLOCKED"`
  - `MAKE_SELLABLE.status == "BLOCKED"`
  - 所有 `execution_allowed == false`
- 失败退出：记录错误，停止测试

#### Phase 3: C2 Dry-Run（无 Ozon 调用）

**步骤 3.1**：调用 C2 生成 dry-run 结果
```python
from app.services.one_click_guarded_executor_dry_run import build_one_click_guarded_executor_dry_run

dry_run_result = build_one_click_guarded_executor_dry_run(action_plan)
```

**步骤 3.2**：验证 C2 输出
- 成功条件：
  - `dry_run_result["mode"] == "dry_run"`
  - `CREATE_CARD.executor_status == "SKIPPED_NO_OP"`
  - `UPDATE_PRICE.executor_status == "DRY_RUN_READY_NOT_EXECUTED"`
  - `UPDATE_STOCK.executor_status == "BLOCKED"`
  - 所有 `execution_allowed == false`
  - 所有 `attempted == false`
  - 所有 `executed == false`
- 失败退出：记录错误，停止测试

#### Phase 4: C5 Real-Mode Skeleton（无 Ozon 调用）

**步骤 4.1**：调用 C5 生成 real-mode 骨架
```python
from app.services.one_click_guarded_executor_real_mode import build_one_click_guarded_executor_real_mode

real_mode_result = build_one_click_guarded_executor_real_mode(action_plan)
```

**步骤 4.2**：验证 C5 输出
- 成功条件：
  - `real_mode_result["mode"] == "real_mode_locked"`
  - `CREATE_CARD.executor_status == "SKIPPED_NO_OP"`
  - `UPDATE_PRICE.executor_status == "LOCKED_WAITING_FOR_AUTHORIZATION"`
  - `UPDATE_STOCK.executor_status == "BLOCKED"`
  - 所有 `execution_allowed == false`
  - 所有 `attempted == false`
  - 所有 `executed == false`
- 失败退出：记录错误，停止测试

#### Phase 5: C6 Authorization Gate（无 Ozon 调用）

**步骤 5.1**：构建授权请求
```python
authorization_request = {
    "product_id": 38,
    "offer_id": "PLATFORM-38",
    "requested_actions": ["CREATE_CARD", "UPDATE_PRICE", "UPDATE_STOCK"],
    "explicit_operator_confirmation": True,
}
```

**步骤 5.2**：调用 C6 判断授权
```python
from app.services.one_click_real_execution_authorization_gate import build_one_click_real_execution_authorization_gate

auth_gate = build_one_click_real_execution_authorization_gate(
    action_plan=action_plan,
    real_mode_plan=real_mode_result,
    authorization_request=authorization_request,
)
```

**步骤 5.3**：验证 C6 输出
- 成功条件：
  - `auth_gate["authorization_status"] == "REAL_EXECUTION_STAGE_LOCKED"`
  - `auth_gate["execution_allowed"] == false`
  - `CREATE_CARD` 在 `allowed_actions` 且 `authorization_status == "NO_OP_SAFE_SKIP"`
  - `UPDATE_PRICE` 在 `blocked_actions` 且 `authorization_status == "READY_ACTION_LOCKED"`
  - `UPDATE_STOCK` 在 `blocked_actions` 且 `authorization_status == "BLOCKED_ACTION_REQUESTED"`
  - 所有 `would_*` flags == `false`
- 失败退出：记录错误，停止测试

#### Phase 6: 安全验证（无 Ozon 调用）

**步骤 6.1**：验证无 Ozon 调用
- 检查所有模块的 `safety["no_ozon_api_call"] == true`
- 成功条件：全部为 true
- 失败退出：记录错误，停止测试

**步骤 6.2**：验证无写入
- 检查所有模块的 `execution_allowed == false`
- 检查所有模块的 `would_*` flags == `false`
- 成功条件：全部为 false
- 失败退出：记录错误，停止测试

**步骤 6.3**：验证无外部依赖
- 确认没有读取 `.env`
- 确认没有读取 tokens/secrets/cookies
- 确认没有调用 Ozon API
- 成功条件：全部确认
- 失败退出：记录错误，停止测试

## 5. 成功条件汇总

### 5.1 整体成功条件

1. **C1 计划正确**：
   - NO_OP: CREATE_CARD, IMPORT_IMAGES
   - READY: UPDATE_PRICE
   - BLOCKED: UPDATE_STOCK, MAKE_SELLABLE

2. **C2 Dry-Run 正确**：
   - SKIPPED_NO_OP: CREATE_CARD, IMPORT_IMAGES
   - DRY_RUN_READY_NOT_EXECUTED: UPDATE_PRICE
   - BLOCKED: UPDATE_STOCK, MAKE_SELLABLE

3. **C5 Real-Mode 正确**：
   - SKIPPED_NO_OP: CREATE_CARD, IMPORT_IMAGES
   - LOCKED_WAITING_FOR_AUTHORIZATION: UPDATE_PRICE
   - BLOCKED: UPDATE_STOCK, MAKE_SELLABLE

4. **C6 Authorization Gate 正确**：
   - authorization_status: REAL_EXECUTION_STAGE_LOCKED
   - allowed_actions: [CREATE_CARD, IMPORT_IMAGES] (NO_OP safe skip)
   - blocked_actions: [UPDATE_PRICE, UPDATE_STOCK, MAKE_SELLABLE]

5. **安全验证通过**：
   - 无 Ozon API 调用
   - 无写入操作
   - 无外部依赖读取

### 5.2 每一步成功条件

| 步骤 | 成功条件 |
|------|----------|
| 1.1 Python 环境 | Python 3.14.x |
| 1.2 依赖测试 | 所有测试通过 |
| 2.1 快照构建 | 无异常 |
| 2.2 C1 调用 | 无异常 |
| 2.3 C1 验证 | 状态符合预期 |
| 3.1 C2 调用 | 无异常 |
| 3.2 C2 验证 | 状态符合预期 |
| 4.1 C5 调用 | 无异常 |
| 4.2 C5 验证 | 状态符合预期 |
| 5.1 授权请求 | 无异常 |
| 5.2 C6 调用 | 无异常 |
| 5.3 C6 验证 | 状态符合预期 |
| 6.1 无 Ozon | 全部 true |
| 6.2 无写入 | 全部 false |
| 6.3 无外部 | 全部确认 |

## 6. 失败退出条件

### 6.1 环境失败

| 失败类型 | 退出动作 |
|----------|----------|
| Python 版本不对 | 停止测试，报告环境错误 |
| 依赖测试失败 | 停止测试，修复代码 |

### 6.2 C1 失败

| 失败类型 | 退出动作 |
|----------|----------|
| 版本不匹配 | 停止测试，检查 C1 版本 |
| 状态不符合预期 | 停止测试，检查快照输入 |
| execution_allowed 不是 false | 停止测试，检查 C1 安全规则 |

### 6.3 C2 失败

| 失败类型 | 退出动作 |
|----------|----------|
| 版本不匹配 | 停止测试，检查 C2 版本 |
| 状态不符合预期 | 停止测试，检查 C1 输出 |
| attempted/executed 不是 false | 停止测试，检查 C2 安全规则 |

### 6.4 C5 失败

| 失败类型 | 退出动作 |
|----------|----------|
| 版本不匹配 | 停止测试，检查 C5 版本 |
| 状态不符合预期 | 停止测试，检查 C1 输出 |
| mode 不是 real_mode_locked | 停止测试，检查 C5 安全规则 |

### 6.5 C6 失败

| 失败类型 | 退出动作 |
|----------|----------|
| 版本不匹配 | 停止测试，检查 C6 版本 |
| authorization_status 不对 | 停止测试，检查授权请求 |
| execution_allowed 不是 false | 停止测试，检查 C6 安全规则 |

### 6.6 安全验证失败

| 失败类型 | 退出动作 |
|----------|----------|
| 有 Ozon API 调用 | 停止测试，检查代码路径 |
| 有写入操作 | 停止测试，检查代码路径 |
| 有外部依赖读取 | 停止测试，检查代码路径 |

## 7. 如何确认没有误写 Ozon

### 7.1 代码层面确认

1. **C1～C6 都是纯函数**：
   - 无 `import requests` 或 `import httpx`
   - 无 `os.environ` 或 `os.getenv`
   - 无 `open()` 文件操作
   - 无数据库连接

2. **所有 execution_allowed 强制 false**：
   - C1: `execution_allowed = False`
   - C2: `execution_allowed = False`
   - C5: `execution_allowed = False`
   - C6: `execution_allowed = False`

3. **所有 would_* flags 强制 false**：
   - `would_create_card = False`
   - `would_import_images = False`
   - `would_update_price = False`
   - `would_update_stock = False`
   - `would_make_sellable = False`
   - `would_publish = False`

### 7.2 运行时确认

1. **无网络调用**：
   - 使用 `pytest` 运行测试，无真实 HTTP 请求
   - 所有测试都是纯内存操作

2. **无副作用**：
   - 相同输入 → 相同输出（确定性）
   - 无全局状态修改
   - 无文件写入

3. **安全标志检查**：
   ```python
   assert result["safety"]["no_ozon_api_call"] is True
   assert result["safety"]["no_stock_write"] is True
   assert result["safety"]["no_price_write"] is True
   assert result["safety"]["no_image_import"] is True
   assert result["safety"]["no_publish"] is True
   assert result["safety"]["no_warehouse_write"] is True
   ```

### 7.3 测试后确认

1. **检查测试覆盖率**：
   ```bash
   py -3.14 -m pytest tests/test_one_click_*.py -v
   ```
   - 所有测试通过
   - 无 skip 或 xfail

2. **检查 git 状态**：
   ```bash
   git status --short
   ```
   - 无意外文件修改
   - 无 `.env` 或 secrets 文件变更

3. **检查日志**：
   - 无 Ozon API 调用日志
   - 无外部 HTTP 请求日志

## 8. 下一步实施建议

### 8.1 C8 阶段建议

创建测试脚本 `tests/test_c7_first_real_call_design.py`：
- 实现 Phase 1～6 的完整测试流程
- 验证所有成功条件
- 确认无 Ozon 调用

### 8.2 C9 阶段建议（未来）

如果需要真实调用 Ozon：
1. 创建新的 `one_click_real_executor.py`（真实执行器）
2. 需要 **明确的用户授权**
3. 需要 **confirmation token**
4. 需要 **单独的测试环境**
5. **禁止**在 C1～C6 架构中混入真实调用

### 8.3 安全边界

**永远保持**：
- C1～C6 是纯函数，无真实调用
- 所有 `execution_allowed` 默认 `false`
- 所有 `would_*` flags 默认 `false`
- 真实执行需要 **单独授权** + **单独模块**

## 9. 附录：Product 38 测试数据

### 9.1 商品身份快照
```python
PRODUCT_38_IDENTITY = {
    "product_id": 38,
    "offer_id": "PLATFORM-38",
    "ozon_product_id": 5178756010,
    "sku": 4805980873,
}
```

### 9.2 真实状态快照
```python
PRODUCT_38_REAL_STATE = {
    "real_state_status": "ALREADY_EXISTS",
    "has_real_ozon_product": True,
    "has_real_sku": True,
}
```

### 9.3 仓库库存快照
```python
PRODUCT_38_WAREHOUSE_STOCK = {
    "warehouse_ready": False,
    "stock_ready": False,
    "can_publish_card": True,
    "can_make_sellable": False,
}
```

### 9.4 定价快照
```python
PRODUCT_38_PRICING = {
    "price": 735.0,
    "currency_code": "CNY",
    "price_ready": True,
}
```

### 9.5 图片快照
```python
PRODUCT_38_IMAGES = {
    "images_ready": True,
    "main_image_ready": True,
    "images_imported": True,
    "image_count": 5,
}
```

### 9.6 预期 C1 结果
```python
EXPECTED_C1_RESULT = {
    "version": "one_click_listing_action_plan_v1",
    "actions": [
        {"action": "CREATE_CARD", "status": "NO_OP", "reason": "PRODUCT_ALREADY_EXISTS_ON_OZON"},
        {"action": "IMPORT_IMAGES", "status": "NO_OP", "reason": "IMAGES_ALREADY_IMPORTED"},
        {"action": "UPDATE_PRICE", "status": "READY", "reason": "PRICE_READY"},
        {"action": "UPDATE_STOCK", "status": "BLOCKED", "reason": "STOCK_OR_WAREHOUSE_NOT_READY"},
        {"action": "MAKE_SELLABLE", "status": "BLOCKED", "reason": "STOCK_OR_WAREHOUSE_NOT_READY"},
    ],
    "execution_allowed": False,
    "ozon_api_allowed": False,
    "real_write_allowed": False,
}
```

---

**文档版本**：C7 设计文档 v1
**创建时间**：2026-06-28
**状态**：设计完成，待实施
**安全边界**：无真实执行代码，无 Ozon 调用，无写入操作
