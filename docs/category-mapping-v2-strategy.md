# Ozon 类目映射 V2 策略

更新时间：2026-06-05

## 核心结论

批量上品不能按 SKU 进入 Ozon Seller 后台逐个提取类目/type。Seller UI 只保留为冷启动校准和异常复核入口，主流程必须改成可复用的类目映射引擎。

## 外部对标

- Amazon SP-API 的 Product Type Definitions API 提供按 marketplace 和 product type 获取属性与数据要求的 schema，并支持基于商品名获取 product type recommendation。结论：平台侧类目/类型/属性要求应作为元数据缓存和校验 schema 使用。
- eBay Taxonomy API 提供 category tree、category suggestions、category aspects 和 required/recommended aspect metadata。结论：候选类目可以由 API/语义推荐产生，但最终要用类目属性要求校验。
- Ozon Seller API 支持通过 API 上传商品，商品 import 需要 `description_category_id`、`type_id` 和类目相关必填属性；Ozon 的公开帮助也明确 API 用于大批量商品上传。结论：Ozon 批量链路应围绕官方元数据、import 状态和错误反馈闭环，而不是依赖每个 SKU 的 Seller UI 操作。
- Akeneo、Channable、Mirakl 等 PIM/feed/marketplace 系统都把 category mapping 做成渠道级配置、规则、AI 辅助分类和人工审核队列。结论：行业通用做法是“源类目/商品族 -> 目标渠道类目规则”，不是“每个 SKU 重新选一次”。

## 目标架构

```text
1688 商品事实 / 源类目 / 标题关键词 / SKU 规格
-> 商品族归一化
-> Ozon 官方类目/type/属性元数据缓存
-> 可复用映射规则候选
-> 语义/AI Top-K 候选排序
-> 正向证据与否定证据硬校验
-> 高置信自动写入本地 payload
-> 中置信进入人工队列
-> 低置信阻断
-> import 成功/失败反馈回写映射库
```

## 证据分层

正向证据：
- Ozon import 成功且 import status 无类目/type 错误。
- 官方元数据响应能证明 category/type/attribute 组合完整可用。
- Seller UI 精确选择路径，仅用于未知商品族的冷启动校准。

否定证据：
- Ozon import 错误，例如 `description_category_has_no_description_type`。
- 本地 `rejected_category_type_pairs.json` 中的已知坏 pair。
- 继承父类 category id、缺正向 import-safe 证据、属性探测失败或商品事实不匹配。

非证据：
- 语义相似。
- AI 觉得像。
- 属性接口能返回字段但没有 import-safe 证明。
- Seller UI 页面截图缺少精确 category/type/path。

## 批量流程

- 新商品先按商品族查映射库；命中高置信映射时本地自动补 `description_category_id/type_id`。
- 未命中时从官方树和语义候选生成 Top-K，但不直接放行。
- 同一商品族只需要一次人工校准；校准通过后沉淀为规则，后续同族商品复用。
- import 成功自动提升映射可信度；import 失败自动写否定证据并阻断同 pair 复用。
- 人工队列按商品族聚合，不按 SKU 排队。

## 当前项目差距

- 已有 resolver、AI selector、positive/rejected evidence、batch/gap reports，安全门禁方向正确。
- 当前缺的是“商品族级 reusable mapping table”和“反馈学习闭环”，所以系统仍表现得像在收集单品证据。
- LP-7 的 `17028968/95238` 已被真实 import 否定，不能再作为正向证据。
- 现有 Seller UI 证据采集不应继续扩展为每 SKU 必经流程。

## 实施顺序

1. 新增本地商品族映射表：source_family、source_category、normalized_keywords、description_category_id、type_id、confidence、evidence_source、status。
2. 把 `positive_category_type_pairs.json` 和 `rejected_category_type_pairs.json` 接入映射决策，而不是只做报告。
3. 批量 preflight 优先查映射表；只有 unknown family 才生成候选和人工复核项。
4. import status 扫描器自动回写成功/失败反馈。
5. 工作台展示“按商品族聚合”的人工复核队列，禁止按 SKU 展开成 1:1 Seller UI 任务。

## 验收条件

- 一个商品族完成一次人工校准后，同族后续商品不再要求 Seller UI 类目取证。
- 批量报告输出 auto_mapped / needs_review / blocked 三类统计。
- 已知坏 pair `17028968/95238` 永远不能被映射引擎自动推荐或写入正向证据。
- 本地 dry-run 不执行真实发布、改价、库存、仓库或批量写入。

## 参考资料

- Amazon SP-API Product Type Definitions API: https://developer-docs.amazon.com/sp-api/docs/product-type-definitions-api
- eBay Taxonomy API: https://developer.ebay.com/api-docs/commerce/taxonomy/static/overview.html
- Ozon Seller API help: https://docs.ozon.com/global/api/intro/
- Ozon category and product type help: https://docs.ozon.com/global/products/requirements/product-info/category/
- Ozon product type help: https://docs.ozon.com/global/en/products/requirements/product-info/product-type/
- Akeneo category mapping: https://help.akeneo.com/en_US/adobe-commerce-connector-configuring-structural-data/adobe-commerce-connector-filter-and-map-category
- Channable categories: https://helpcenter.channable.com/hc/en-us/sections/360003338839-Categories
- Mirakl catalog data mapping: https://www.mirakl.com/en-us/products/mirakl-catalog-manager
