# Product 38 Final Authorization Request

This document is a record-only authorization prompt for Product 38. It is not an execution plan, publish command, DB migration, image pipeline run, adapter implementation, or API call.

## Current verified state

- Product 38 final pre-publish audit: passed
- `ready_for_operator_review=True`
- `ready_for_publish=False`
- `ready_for_real_execution=False`
- `can_request_user_publish_authorization=True`
- `actual_publish_allowed=False` until explicit authorization
- DB write: not authorized
- Ozon publish: not authorized
- image execution: blocked
- real adapter execution: not authorized

## Authorization items

### 1. DB listing field write

- Purpose: write confirmed listing fields into the local DB or draft state
- Current status: `NOT_AUTHORIZED`
- Default: `DENY`
- Risk: changes local business state
- Requires explicit user approval: `YES`

### 2. Ozon publish API write

- Purpose: perform a real Ozon listing or publish write operation
- Current status: `NOT_AUTHORIZED`
- Default: `DENY`
- Risk: real marketplace business action
- Requires explicit user approval: `YES`
- Depends on: DB listing field write approval

### 3. real image execution

- Purpose: read, process, or generate real product images
- Current status: `BLOCKED`
- Default: `DENY`
- Risk: reads image assets and triggers image-processing workflow
- Requires explicit user approval: `YES`

### 4. real adapter execution

- Purpose: execute real adapters, such as OCR, translation, background removal, template rendering, inpainting, or related tools
- Current status: `NOT_AUTHORIZED`
- Default: `DENY`
- Risk: may trigger OCR, vision, provider, or external-tool execution
- Requires explicit user approval: `YES`

## Safe authorization response format

```text
我授权以下事项：

[ ] DB listing field write
[ ] Ozon publish API write
[ ] real image execution
[ ] real adapter execution

限制条件：
- product_id：38
- 是否允许真实 Ozon 发布：是/否
- 是否允许 DB 写入：是/否
- 是否允许读取/处理图片：是/否
- 是否允许 OCR / vision / provider / 外部 API：是/否
- 授权有效范围：仅本次 / 长期
```

## Default deny rule

If the user does not explicitly authorize each item, that item remains `DENY`.

Ambiguous phrases such as "continue", "ok", "proceed", or "move forward" do not authorize real publishing, DB writes, image execution, or adapter execution.

The previous state `can_request_user_publish_authorization=True` only means this authorization discussion can happen. It does not mean any authorization has already been granted.

## Safety boundary

This document is record-only.

- It does not execute DB write.
- It does not execute Ozon publish.
- It does not read, process, or generate images.
- It does not call OCR, vision, AI/provider, or external API.
- It does not create a real adapter.
- It does not add a provider SDK.
- It does not add a background task.
- It does not add an automatic publish entrypoint.
