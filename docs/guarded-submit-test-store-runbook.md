# Guarded Submit 测试店铺建卡 Runbook

本 runbook 只描述人工操作流程，本身不执行真实 Ozon 写入。真实提交必须由用户显式提供确认 token：`CREATE_CARD:{run_id}`。禁止一键真实提交按钮。

## 1. 范围

仅允许在已确认的测试店铺/测试账号中创建商品卡。

禁止操作：
- 不写库存。
- 不改仓库。
- 不批量发布。
- 不改价，除非该价格已经在本次 preflight 批准的商品卡 payload 中。
- 不打印、不记录、不暴露任何密钥或 token 实际值。

## 2. 前置条件

执行真实提交前必须同时满足：
- 目标账号是测试店铺/测试账号，不是生产店铺。
- Ozon 凭证只通过环境变量或配置名称引用，不输出 secret value。
- preflight 包存在于 `data/listing_preflight/{run_id}/`。
- 包内存在 `payload.json` 和 `preflight_report.json`。
- `preflight_report.json` 中 `ready_for_high_quality_submit=True`。
- 商品卡目标分数达到 90+，且 blockers 为空。
- 已执行 dry-run，并生成 `guarded_submit_dry_run.json`。
- `GET /api/listing-preflight/{run_id}/guarded-submit` 返回 `dry_run_matches_current_package=True`。

审计 hash 不存放在独立文本文件中。审计字段存在于 dry-run/result/status JSON：
- `payload_sha256`
- `preflight_report_sha256`
- `submit_item_sha256`
- `current_audit`
- `dry_run_matches_current_package`
- `real_result_matches_current_package`

## 3. 手动流程

### Step 1: 读取 preflight 包

```http
GET /api/listing-preflight/{run_id}
```

核对：
- `payload.json`
- `preflight_report.json`
- `ready_for_high_quality_submit=True`
- blockers 为空
- 分数 90+

### Step 2: 执行 dry-run

```http
POST /api/listing-preflight/{run_id}/guarded-submit
Content-Type: application/json

{
  "mode": "dry_run"
}
```

预期：
- 不调用真实 Ozon 写接口。
- 本地生成 `guarded_submit_dry_run.json`。
- 返回 `ozon_write_performed=false`。
- 返回 `no_stock_mutation=true`。

### Step 3: 查询 guarded submit 状态

```http
GET /api/listing-preflight/{run_id}/guarded-submit
```

必须核对：
- `current_audit.payload_sha256`
- `current_audit.preflight_report_sha256`
- `current_audit.submit_item_sha256`
- `dry_run_matches_current_package=True`
- `real_result_matches_current_package` 在真实提交前为 `null`

如果 `dry_run_matches_current_package=False`，立即中止，重新生成 preflight 或重新执行 dry-run。

### Step 4: 人工构造确认 token

用户必须手动构造并确认：

```text
CREATE_CARD:{run_id}
```

禁止自动生成、预填、隐藏复制或一键真实提交按钮。

### Step 5: 真实提交

只有在用户显式确认后，才允许执行：

```http
POST /api/listing-preflight/{run_id}/guarded-submit
Content-Type: application/json

{
  "mode": "real",
  "confirmation": "CREATE_CARD:{run_id}"
}
```

预期：
- 只创建商品卡。
- 不写库存。
- 不改价。
- 不写仓库。
- 生成 `guarded_submit_result.json`。
- 返回 Ozon task/result 信息。

### Step 6: 记录证据

记录但不泄露密钥：
- `{run_id}`
- dry-run 响应
- status 响应
- `payload_sha256`
- `preflight_report_sha256`
- `submit_item_sha256`
- `guarded_submit_dry_run.json`
- `guarded_submit_result.json`
- Ozon task/result 响应
- 用户显式确认记录

## 4. 中止规则

出现任一情况立即中止：
- 目标不是测试店铺/测试账号。
- Ozon 凭证未配置。
- preflight 包缺失。
- `payload.json` 或 `preflight_report.json` 缺失。
- `ready_for_high_quality_submit` 不是 `True`。
- 分数低于 90。
- blockers 非空。
- 未执行 dry-run。
- `dry_run_matches_current_package=False`。
- 审计 hash 缺失或与当前包不一致。
- payload 或 submit item 出现意外 `stock`、`stocks`、`warehouse`、`warehouse_id` 字段。
- Ozon API 返回错误。
- 用户未提供完全匹配的 `CREATE_CARD:{run_id}`。

## 5. 多语言与图片安全

俄语内容必须保持俄文原文，不得反向翻译成中文。

图片与 prompt 必须满足：
- 无中文字符。
- 无纯白底图要求。
- 无促销角标。
- 无价格标签。
- 高端专业摄影风格。

## 6. 文件清单

preflight 包：
- `data/listing_preflight/{run_id}/payload.json`
- `data/listing_preflight/{run_id}/preflight_report.json`
- `data/listing_preflight/{run_id}/guarded_submit_dry_run.json`
- `data/listing_preflight/{run_id}/guarded_submit_result.json`

接口：
- `POST /api/listing-preflight/{run_id}/guarded-submit`
- `GET /api/listing-preflight/{run_id}/guarded-submit`
