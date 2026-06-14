# Ozon Platform 本地验收报告

生成时间：2026-05-29 03:30 CST

## 当前跑通程度

- 主平台入口已收敛到 `/selection/manual`。
- `/selection` 和 `/pipeline` 已重定向到新的半自动选品上架工作台，避免用户进入旧断裂页面。
- 新增本地上架预检 API：
  - `POST /api/listing-preflight/from-collected/{product_id}`
  - `GET /api/listing-preflight/{run_id}`
  - `POST /api/listing-preflight/{run_id}/confirm`
- 预检只生成本地 payload、评分报告和 dry-run 记录，不真实发布、不改价、不改库存、不上传生产 Ozon。
- `/api/pipeline/start` 不再 500，已改为明确返回 `410`，提示使用新工作台和预检 API。

## 本地命令证据

```powershell
py -m pytest tests\test_listing_preflight.py tests\test_pipeline_validator.py -q
```

结果：`10 passed, 5 warnings`

```powershell
node --check app\static\js\selection-manual.js
```

结果：退出码 `0`

```powershell
py -m py_compile app\routers\pipeline.py app\routers\pages.py app\routers\listing_preflight.py app\services\listing_preflight.py
```

结果：退出码 `0`

```powershell
Invoke-WebRequest http://127.0.0.1:8000/selection/manual
```

结果：`200`

```powershell
Invoke-WebRequest http://127.0.0.1:8000/selection -MaximumRedirection 0
```

结果：`302 -> /selection/manual`

```powershell
POST http://127.0.0.1:8000/api/pipeline/start
```

结果：`410`

## 当前样例评分

用现有采集商品 ID `6` 生成预检包：

- run_id: `LP-6-20260528192545`
- package_dir: `D:\ozon\ozon-platform\data\listing_preflight\LP-6-20260528192545`
- score: `40`
- quality_level: `LOW`
- ready_for_high_quality_submit: `false`

阻断项：

- 缺少 Ozon `description_category_id` 或 `type_id`
- 没有可解释的必填属性清单，无法保证任意类目高质量上架
- 标题不是合格俄文标题
- 缺少尺寸字段

已通过项：

- 图片数量与主图
- SKU 唯一或已选择
- 未发现中文、价格、折扣、联系方式、夸张词
- payload 不包含库存/仓库字段

## 剩余风险

- 高质量任意类目上架的核心缺口不是 UI，而是 Ozon 类目/type/属性字典链路。
- 目前预检能阻断低质 payload，但不会凭空猜测 Ozon 必填属性。
- 真实发布接口仍被阻断，需要在类目属性、内容生成、图片合规都达到 HIGH 后再接 guarded submit。
- 当前 PowerShell 偶尔显示中文乱码，但浏览器和 HTTP UTF-8 响应正常；这不是俄语字体问题。

## 下一步人工验收

1. 打开 `http://127.0.0.1:8000/selection/manual`。
2. 左侧选择采集商品。
3. 点击“分析商品”。
4. 分析通过后点击“上架预检”。
5. 查看评分、阻断项和 payload。
6. 当前库存保持人工设置，系统不会自动写库存。

## 最优后续方案

下一阶段必须接入 Ozon 官方类目元数据：

- 通过 Ozon API 读取 `description_category_id`、`type_id`、必填属性、可选属性、字典值。
- 把属性补齐结果写回 `CollectedProduct.ozon_attributes`，并保留 `_required_attribute_ids` 与 `_type_id`，保证评分可解释。
- 内容生成器只生成俄文标题、俄文描述、事实卖点和图片 prompt，不允许中文残留、价格、折扣、联系方式。
- 预检评分达到 `90+` 后才允许 dry-run；真实提交必须再走一次显式确认。
