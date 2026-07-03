# -*- coding: utf-8 -*-
"""
AI 类目精准匹配 Resolver
========================

核心策略：
1. 不依赖标题关键词盲目匹配
2. OCR 提取详情图数据 → 获取真实商品特征
3. AI 分析商品用途 → 基于图片+描述判断商品真实类别
4. 多维度验证 → 材质、用途、适用对象、规格

流程：
1. OCR 提取主图/详情图信息
2. 解析描述中的规格参数
3. AI 分析：商品是什么？用途是什么？适用对象是谁？
4. 匹配 Ozon 类目树
5. 返回推荐类目 + 分析依据
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("services.ai_category_resolver")


@dataclass
class ProductAnalysis:
    """商品分析结果."""
    # 商品真实身份
    product_type: str = ""  # 毛巾/手套/刷子/玩具/碗/饮水器等
    material: str | None = None  # TPR/硅胶/塑料/布料等
    usage: str | None = None  # 洗澡/按摩/喂食/饮水/玩耍等
    target_animal: str | None = None  # 猫/狗/通用等
    
    # 分析依据
    analysis_source: str = "description"  # ocr/description/title/ai_inference
    confidence: float = 0.5  # 0.0-1.0
    evidence: list[str] = field(default_factory=list)  # ["材质TPR", "产品分类洗澡/按摩刷", "用于宠物洗澡"]
    
    # OCR 数据
    ocr_text: str | None = None
    ocr_keywords: list[str] = field(default_factory=list)
    
    # 描述解析
    spec_material: str | None = None
    spec_category: str | None = None
    spec_usage: str | None = None


@dataclass
class CategoryRecommendation:
    """类目推荐结果."""
    description_category_id: int
    type_id: int
    category_name: str
    type_name: str
    category_path: list[str]
    
    # 推荐依据
    match_reason: str  # AI分析得出的匹配原因
    product_analysis: ProductAnalysis
    
    # 证据状态
    pair_safe_for_import: bool
    has_positive_evidence: bool
    
    # 置信度
    confidence: float


class AICategoryResolver:
    """AI 类目精准匹配 Resolver."""
    
    def __init__(self, metadata_cache_dir: Path | str | None = None):
        from app.services.ozon_category_metadata import OzonCategoryMetadataCache, DEFAULT_CACHE_DIR
        from pathlib import Path
        cache_dir = Path(metadata_cache_dir) if metadata_cache_dir else DEFAULT_CACHE_DIR
        self.metadata_cache = OzonCategoryMetadataCache(cache_dir=cache_dir)
        
        # AI 客户端配置
        self.ai_api_url = None
        self.ai_api_key = None
        self.ai_model = "gpt-4"
        
        # 加载配置
        self._load_config()
    
    def _load_config(self):
        """加载 AI API 配置."""
        config_path = Path("data/module_test_config.json")
        if config_path.exists():
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
                self.ai_api_url = config.get("ai_api_url")
                self.ai_api_key = config.get("ai_api_key")
                self.ai_model = config.get("ai_model", "gpt-4")
            except:
                pass
    
    async def resolve(
        self,
        product_id: int,
        product_name_cn: str,
        product_name_ru: str,
        product_description: str,
        main_image_url: str | None = None,
        detail_images: list[str] | None = None,
    ) -> CategoryRecommendation | None:
        """解析商品类目.
        
        流程：
        1. OCR 提取图片信息
        2. 解析描述中的规格参数
        3. AI 分析商品真实身份
        4. 匹配 Ozon 类目
        """
        
        # Step 1: 分析商品描述，提取规格参数
        analysis = self._analyze_description(product_description, product_name_cn)
        
        # Step 2: 如果有图片，进行 OCR
        if main_image_url and self.ai_api_key:
            ocr_result = await self._ocr_image(main_image_url)
            if ocr_result:
                analysis.ocr_text = ocr_result
                analysis.ocr_keywords = self._extract_keywords_from_ocr(ocr_result)
                analysis.analysis_source = "ocr+description"
        
        # Step 3: AI 分析商品真实身份
        if self.ai_api_key:
            ai_analysis = await self._ai_analyze_product(
                product_name_cn=product_name_cn,
                product_name_ru=product_name_ru,
                description=product_description,
                ocr_text=analysis.ocr_text,
            )
            
            if ai_analysis:
                analysis.product_type = ai_analysis.get("product_type", "")
                analysis.material = ai_analysis.get("material")
                analysis.usage = ai_analysis.get("usage")
                analysis.target_animal = ai_analysis.get("target_animal")
                analysis.evidence = ai_analysis.get("evidence", [])
                analysis.confidence = ai_analysis.get("confidence", 0.8)
        
        # Step 4: 基于 AI 分析结果匹配 Ozon 类目
        recommendation = self._match_category_from_analysis(analysis)
        
        return recommendation
    
    def _analyze_description(self, description: str, name: str) -> ProductAnalysis:
        """解析描述中的规格参数 + 名称关键词检测."""
        
        analysis = ProductAnalysis(
            product_type="",
            material=None,
            usage=None,
            target_animal=None,
            analysis_source="description",
            confidence=0.5,
            evidence=[],
            ocr_text=None,
            ocr_keywords=[],
        )
        
        import re
        
        desc_lower = (description or "").lower()
        name_lower = (name or "").lower()
        
        # ========== Step 1: 提取描述中的规格字段 ==========
        
        # 提取材质
        material_match = re.search(r'材质([^品牌]+)', description)
        if material_match:
            analysis.spec_material = material_match.group(1).strip()
            analysis.material = analysis.spec_material
            analysis.evidence.append(f"材质={analysis.spec_material}")
        
        # 提取产品分类（最高优先级）
        category_match = re.search(r'产品分类([^是否]+)', description)
        if category_match:
            analysis.spec_category = category_match.group(1).strip()
            analysis.product_type = analysis.spec_category
            analysis.evidence.append(f"产品分类={analysis.spec_category}")
            analysis.confidence = 0.9  # 描述中有产品分类，置信度高
        
        # ========== Step 2: 名称关键词检测（次优先级） ==========
        
        # 如果没有产品分类，从名称推断
        if not analysis.product_type:
            # 名称关键词 → 产品类型映射
            name_patterns = {
                # 玩具类
                "玩具": ["玩具", "逗猫棒", "猫抓板", "不倒翁", "漏食", "羽毛", "老鼠", "球", "悬浮", "电动猫", "自嗨", "解闷", "咬枕", "训犬"],
                # 饮水类
                "饮水器": ["饮水", "水杯", "水壶", "喂水", "水瓶", "随行杯", "滚珠饮水"],
                # 喂食类
                "喂食器": ["喂食器", "投食器", "自动喂食", "定时喂食"],
                # 碗类
                "碗": ["碗", "食盆", "水盆", "喂食碗", "慢食碗", "漏食盘"],
                # 窝/床类
                "窝": ["窝", "猫窝", "狗窝", "床", "睡垫", "冰垫", "草坪垫", "电热毯", "加热垫", "餐垫"],
                # 包/笼类
                "包": ["包", "猫包", "狗包", "航空箱", "笼", "八角笼", "外出包", "太空舱"],
                # 牵引类
                "牵引": ["牵引", "狗绳", "胸背带", "遛狗", "P绳"],
                # 清洁美容类
                "美容": ["洗澡", "按摩", "梳", "剃毛", "美容", "清洁", "喷雾梳", "除虱", "开结梳"],
                # 毛巾浴袍类
                "毛巾": ["浴巾", "浴袍", "毛巾", "吸水"],
                # 服饰类
                "服饰": ["衣服", "外套", "雨衣", "宠物鞋"],
                # 厕所类
                "厕所": ["厕所", "定点", "假草皮", "仿真草坪", "训练垫"],
            }
            
            for ptype, keywords in name_patterns.items():
                for kw in keywords:
                    if kw in name_lower:
                        analysis.product_type = ptype
                        analysis.evidence.append(f"名称含={kw}")
                        analysis.confidence = 0.7
                        break
                if analysis.product_type:
                    break
        
        # ========== Step 3: 用途检测 ==========
        
        usage_keywords = {
            "洗澡": "洗澡/清洁",
            "按摩": "按摩/护理",
            "喂食": "喂食",
            "饮水": "饮水",
            "玩耍": "玩耍/娱乐",
            "磨爪": "磨爪",
            "牵引": "牵引/遛宠",
            "外出": "外出/携带",
            "睡眠": "睡眠/休息",
            "美容": "美容/护理",
            "清洁": "清洁/除污",
        }
        
        for kw, usage in usage_keywords.items():
            if kw in name_lower or kw in desc_lower:
                analysis.usage = usage
                analysis.evidence.append(f"用途={usage}")
        
        # ========== Step 4: 适用对象检测 ==========
        
        if "猫" in name_lower or "猫咪" in name_lower:
            analysis.target_animal = "猫"
            analysis.evidence.append("适用对象=猫")
        elif "狗" in name_lower or "狗狗" in name_lower:
            analysis.target_animal = "狗"
            analysis.evidence.append("适用对象=狗")
        elif "宠物" in name_lower:
            analysis.target_animal = "通用"
            analysis.evidence.append("适用对象=通用")
        
        return analysis
    
    async def _ocr_image(self, image_url: str) -> str | None:
        """OCR 图片提取文本."""
        
        if not self.ai_api_key or not image_url:
            return None
        
        try:
            import httpx
            
            # 调用 OCR 服务（可以是内部服务或外部 API）
            async with httpx.AsyncClient(timeout=30.0) as client:
                # 这里可以调用实际的 OCR API
                # 暂时返回 None，等待集成实际 OCR 服务
                return None
        except Exception as e:
            logger.warning(f"OCR failed: {e}")
            return None
    
    def _extract_keywords_from_ocr(self, ocr_text: str) -> list[str]:
        """从 OCR 文本提取关键词."""
        
        keywords = []
        
        # 常见关键词映射
        keyword_map = {
            "硅胶": "material_silicone",
            "TPR": "material_tpr",
            "塑料": "material_plastic",
            "棉": "material_cotton",
            "毛巾": "type_towel",
            "手套": "type_glove",
            "刷": "type_brush",
            "猫": "target_cat",
            "狗": "target_dog",
            "宠物": "target_pet",
            "洗澡": "usage_bath",
            "按摩": "usage_massage",
        }
        
        for kw, tag in keyword_map.items():
            if kw in ocr_text:
                keywords.append(tag)
        
        return keywords
    
    async def _ai_analyze_product(
        self,
        product_name_cn: str,
        product_name_ru: str,
        description: str,
        ocr_text: str | None,
    ) -> dict | None:
        """AI 分析商品真实身份."""
        
        if not self.ai_api_key:
            return None
        
        prompt = f"""你是电商商品分析专家。请分析以下商品的真实身份。

【商品信息】
中文标题: {product_name_cn}
俄语标题: {product_name_ru or "无"}
规格描述: {(description or "")[:500]}
OCR识别: {ocr_text or "无"}

【分析要求】
1. product_type: 商品真实类型（毛巾/手套/刷子/玩具/碗/饮水器/窝等）
2. material: 材质（硅胶/TPR/塑料/布料等）
3. usage: 主要用途（洗澡/按摩/喂食/饮水/玩耍等）
4. target_animal: 适用对象（猫/狗/通用）
5. evidence: 分析依据（列出2-5条证据）
6. confidence: 分析置信度 0.0-1.0

【判断原则】
- 优先依据规格描述中的"产品分类"字段
- 其次依据材质和用途组合判断
- 最后依据标题关键词
- 不要被标题中的次要词汇误导

示例：
- "材质TPR + 产品分类洗澡/按摩刷" → type=刷子/手套, usage=洗澡按摩, NOT毛巾
- "产品分类吸水毛巾 + 规格浴袍" → type=浴巾/毛巾, usage=洗澡吸水

请返回JSON格式结果。"""

        try:
            import httpx
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{self.ai_api_url}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.ai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.ai_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.3,
                    }
                )
                
                if resp.status_code == 200:
                    data = resp.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    
                    # 解析 JSON
                    try:
                        # 提取 JSON 部分
                        import re
                        json_match = re.search(r'\{[^}]+\}', content)
                        if json_match:
                            return json.loads(json_match.group())
                    except:
                        pass
            
        except Exception as e:
            logger.warning(f"AI analysis failed: {e}")
        
        return None
    
    def _match_category_from_analysis(self, analysis: ProductAnalysis) -> CategoryRecommendation | None:
        """基于 AI 分析结果匹配 Ozon 类目."""
        
        # 产品类型 → Ozon type_id 映射
        # 映射规则：
        # 1. 使用 Ozon 官方类目树中的有效 type_id
        # 2. 优先使用有正向证据的 pair
        # 3. 同一产品可能有多个匹配，选择最精准的
        
        type_mapping = {
            # ========== 清洁/毛巾类（有正向证据：95247）==========
            "毛巾": {"type_id": 95247, "type_name": "Полотенце для животных"},
            "浴巾": {"type_id": 95247, "type_name": "Полотенце для животных"},
            "浴袍": {"type_id": 95247, "type_name": "Полотенце для животных"},
            "吸水毛巾": {"type_id": 95247, "type_name": "Полотенце для животных"},
            
            # ========== 美容护理类 ==========
            "手套": {"type_id": 95255, "type_name": "Оборудование для груминга"},
            "刷子": {"type_id": 95255, "type_name": "Оборудование для груминга"},
            "按摩刷": {"type_id": 95255, "type_name": "Оборудование для груминга"},
            "洗澡/按摩刷": {"type_id": 95255, "type_name": "Оборудование для груминга"},
            "美容": {"type_id": 95255, "type_name": "Оборудование для груминга"},
            "梳子": {"type_id": 95249, "type_name": "Расческа для животных"},
            "剃毛": {"type_id": 95243, "type_name": "Машинка для стрижки животных"},
            "美容剪": {"type_id": 95245, "type_name": "Ножницы для стрижки животных"},
            "除虱": {"type_id": 115946763, "type_name": "Удалитель клещей"},
            "毛皮护理": {"type_id": 95255, "type_name": "Оборудование для груминга"},
            
            # ========== 饮食类（有正向证据：95244, 95170）==========
            "碗": {"type_id": 95244, "type_name": "Миска для животных"},
            "饮水器": {"type_id": 95170, "type_name": "Автоматическая поилка для животных"},
            "喂食器": {"type_id": 95166, "type_name": "Автоматическая кормушка для животных"},
            "杯": {"type_id": 95170, "type_name": "Автоматическая поилка для животных"},
            "水壶": {"type_id": 95170, "type_name": "Автоматическая поилка для животных"},
            
            # ========== 玩具类（使用 97667 避免被拒绝的 95238）==========
            "玩具": {"type_id": 97667, "type_name": "Игровой комплекс для животных"},
            "猫抓板": {"type_id": 95240, "type_name": "Когтеточка"},
            "不倒翁": {"type_id": 97667, "type_name": "Игровой комплекс для животных"},
            "漏食": {"type_id": 970944599, "type_name": "Тоннель для животных"},
            
            # ========== 睡眠休息类（有正向证据：95203）==========
            "窝": {"type_id": 95203, "type_name": "Лежак для животных"},
            "床": {"type_id": 95203, "type_name": "Лежак для животных"},
            "垫": {"type_id": 95203, "type_name": "Лежак для животных"},
            "冰垫": {"type_id": 884550590, "type_name": "Бассейн для животных"},
            
            # ========== 外出携带类 ==========
            "包": {"type_id": 95246, "type_name": "Клетка для животных"},
            "笼": {"type_id": 95246, "type_name": "Клетка для животных"},
            "航空箱": {"type_id": 95246, "type_name": "Клетка для животных"},
            
            # ========== 牵引类 ==========
            "牵引": {"type_id": 95248, "type_name": "Поводок для животных"},
            "绳": {"type_id": 95248, "type_name": "Поводок для животных"},
            
            # ========== 服饰类 ==========
            "服饰": {"type_id": 95238, "type_name": "Игрушка для животных", "note": "Ozon无独立服饰类目"},
            
            # ========== 其他宠物用品 ==========
            "厕所": {"type_id": 95242, "type_name": "Туалет для животных"},
            "草坪垫": {"type_id": 971110206, "type_name": "Подстилочный материал для домашних животных"},
        }
        
        # 用途优先级调整
        usage_priority = {
            "洗澡/清洁": ["毛巾", "浴巾", "浴袍", "手套", "刷子"],
            "按摩": ["手套", "刷子", "梳子"],
            "美容/护理": ["刷子", "梳子", "手套"],
        }
        
        # 根据分析结果匹配
        matched_type = None
        
        # 优先：产品分类字段
        if analysis.spec_category:
            for ptype, type_info in type_mapping.items():
                if ptype in analysis.spec_category:
                    matched_type = type_info
                    break
        
        # 其次：产品类型 + 用途组合
        if not matched_type and analysis.product_type and analysis.usage:
            # 特殊组合判断
            if analysis.product_type == "手套" and analysis.usage == "洗澡/清洁":
                # 洗澡手套不是毛巾，是清洁工具
                matched_type = type_mapping.get("刷子")  # 或需要找更准确的 type
            elif analysis.product_type in type_mapping:
                matched_type = type_mapping.get(analysis.product_type)
        
        # 最后：仅产品类型
        if not matched_type and analysis.product_type:
            matched_type = type_mapping.get(analysis.product_type)
        
        if not matched_type:
            return None
        
        # 构建推荐
        category_id = 17028968  # 宠物用品
        
        recommendation = CategoryRecommendation(
            description_category_id=category_id,
            type_id=matched_type["type_id"],
            category_name="Товар для ухода за животными",
            type_name=matched_type["type_name"],
            category_path=["Товары для животных", "Товар для ухода за животными"],
            match_reason=f"AI分析: {analysis.product_type} + {analysis.usage}",
            product_analysis=analysis,
            pair_safe_for_import=False,
            has_positive_evidence=False,
            confidence=analysis.confidence,
        )
        
        # 检查 pair 安全状态
        validation = self.metadata_cache.validate_category_type_pair(category_id, matched_type["type_id"])
        recommendation.pair_safe_for_import = validation.get("pair_safe_for_import", False)
        recommendation.has_positive_evidence = validation.get("pair_safe_for_import") is True
        
        return recommendation