# 高质量 Preflight 包修复方案

## 当前问题

商品 5 的 preflight 包 `LP-5-20260528225543` 评分仅 40 分，无法进行高质量上架。主要原因是本地数据库中缺少 Ozon 类目元数据（category_id、type_id、必填属性清单），且俄文标题和描述内容未生成，尺寸数据为零。现有数据不足以自动生成符合 Ozon 规范的上架包。

---

## LP-5-20260528225543 当前状态

**payload.json 关键字段：**
- `offer_id`: PLATFORM-5（有效）
- `name`: "для животных"（俄文短语，长度仅 10 字符，不符合 20-200 要求）
- `description_category_id`: null（缺失）
- `type_id`: null（缺失）
- `price`: "193"（有值）
- `weight`: 42（有值，单位 g）
- `depth/width/height`: 全为 0（缺失尺寸）
- `images`: 6 张 1688 图片（有效）
- `attributes`: []（空，无属性）

**preflight_report.json 核心结论：**
- score: 40
- quality_level: LOW
- ready_for_high_quality_submit: false

**四大阻塞问题：**
1. 缺少 Ozon 类目或 type_id
2. 没有可解释的必填属性清单，无法保证任意类目高质量上架
3. 标题必须是俄文、20-200 字符且无中文
4. 缺少价格、重量或尺寸（注：价格和重量有值，但尺寸全为 0）

---

## 本地数据分析

**商品 5 在 data/ozon.db 的字段状态：**

| 字段 | 值 | 说明 |
|------|-----|------|
| `ozon_category_id` | None | 未选择类目 |
| `ozon_attributes` | {} | 未填写任何属性 |
| `title_ru_seo` | None | 未生成俄文 SEO 标题 |
| `rich_description` | None | 未生成俄文 Rich 描述 |
| `sell_price_rub` | 193.0 | 已有售价 |
| `weight_g` | 42.0 | 已有重量 |
| `length_cm` | 0.0 | 缺失 |
| `width_cm` | 0.0 | 缺失 |
| `height_cm` | 0.0 | 缺失 |
| `price_cny` | 3.8 | 源价格（1688） |
| `images` | 6 张图片 URL | 有效 |

**外部缓存文件：**
- `D:\ozon\Projects\ozon-pipeline-ui\data\ozon_api_cache\description_category_tree_ru.json` 存在，包含 Ozon 类目树数据

---

## 可自动修复项（本地数据充足）

| 问题 | 修复方式 | 状态 |
|------|----------|------|
| 价格字段 | payload 已有 price=193，无需修复 | 已解决 |
| 重量字段 | payload 已有 weight=42，无需修复 | 已解决 |
| 图片数量 | 6 张图片，符合要求 | 已解决 |
| SKU 选择 | 单 SKU 或已选择 | 已解决 |
| 禁词检查 | 未发现中文/联系方式/折扣词 | 已解决 |

---

## 无法自动修复项（需外部/手动数据）

| 问题 | 原因 | 解决途径 |
|------|------|----------|
| Ozon 类目 (description_category_id) | 本地未选择，无法猜测 | 需调用 Ozon API 或手动从类目树选择 |
| type_id | 本地未选择，依赖类目 | 需根据类目查子类型 |
| 必填属性清单 | 未获取属性元数据 | 需调用 `ozon_category_attributes_readonly` API |
| 俄文标题 (20-200字符) | `title_ru_seo` 为 None，现有 name 仅 10 字符 | 需 AI 生成或手动编写 |
| 俄文描述 (500字符以上) | `rich_description` 为 None | 需 AI 生成或手动编写 |
| 尺寸 (长宽高) | 全为 0，源站未采集 | 需手动测量或从 1688 详情提取 |

---

## 结论

**本地数据不足以生成高质量上架包。**

必须先完成以下步骤：
1. 选择 Ozon 类目和 type_id（可从缓存类目树手动选择或 API 查询）
2. 获取该类目的必填属性清单（需 API 或预缓存的属性数据）
3. 生成合规俄文标题和描述（需 AI 服务）
4. 补充商品尺寸数据（需人工测量或爬虫增强）

---

## 推荐下一步

**无法立即继续 Phase 3.3。** 需先执行前置任务：

1. **类目选择任务**：从 `description_category_tree_ru.json` 或 Ozon API 为商品 5 选择合适的类目和 type_id，写入数据库
2. **属性获取任务**：调用 Ozon API 获取所选类目的属性清单，提取必填属性 ID
3. **内容生成任务**：调用 AI 服务生成俄文标题（20-200字符）和描述（500+字符）
4. **尺寸补录任务**：手动填写长宽高，或增强 1688 爬虫采集

完成以上四项后，重新运行 preflight 生成，才能达到 90+ 分。

---

## Phase 3.3 状态

**Phase 3.3 必须等待。** 当前 preflight 包评分 40，距离 90 分目标差距过大，且核心阻塞项（类目、属性、俄文内容、尺寸）均无法从现有本地数据自动修复。需先完成上述前置任务，再重新生成 preflight 包验证。