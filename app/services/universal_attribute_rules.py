# -*- coding: utf-8 -*-
"""
通用属性填充规则引擎 - Universal Attribute Fill Engine

这个模块提供基于属性名称的通用填充规则，适用于所有 Ozon 类目。
设计原则：
1. 基于属性名称匹配，不依赖特定属性 ID
2. 支持多语言匹配（俄语、英语、中文）
3. 智能从商品数据提取属性值
4. 提供置信度评分
5. 支持字典值属性自动查询和匹配
"""
from __future__ import annotations

import re
import logging
import asyncio
import httpx
from dataclasses import dataclass, field
from typing import Any, Callable
from enum import Enum

logger = logging.getLogger("ozon.attribute_rules")

# 全局字典值缓存
_DICTIONARY_CACHE: dict[int, dict[str, int]] = {}  # dictionary_id -> {value_text: value_id}
_OZON_CONFIG: dict = {}  # Ozon API 配置



# 全局字典值缓存
_DICTIONARY_CACHE: dict[int, dict[str, int]] = {}  # dictionary_id -> {value_text: value_id}
_OZON_CONFIG: dict = {}  # Ozon API 配置


def set_ozon_config(client_id: str, api_key: str):
    """设置 Ozon API 配置"""
    global _OZON_CONFIG
    _OZON_CONFIG = {
        'client_id': client_id,
        'api_key': api_key,
    }


def _fetch_dictionary_values_sync(attr_id: int, category_id: int, type_id: int) -> dict[str, int]:
    """
    同步版本：从 Ozon API 获取字典值列表
    
    Args:
        attr_id: 属性ID
        category_id: 类目ID
        type_id: 类型ID
    
    Returns:
        {value_text: value_id} 映射字典
    """
    cache_key = (attr_id, category_id, type_id)
    if cache_key in _DICTIONARY_CACHE:
        return _DICTIONARY_CACHE[cache_key]
    
    if not _OZON_CONFIG:
        logger.warning("Ozon API config not set, cannot fetch dictionary values")
        return {}
    
    try:
        headers = {
            'Client-Id': _OZON_CONFIG['client_id'],
            'Api-Key': _OZON_CONFIG['api_key'],
        }
        
        # 使用 httpx 同步客户端
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                'https://api-seller.ozon.ru/v1/description-category/attribute/values',
                headers=headers,
                json={
                    'description_category_id': category_id,
                    'type_id': type_id,
                    'attribute_id': attr_id,
                    'language': 'RU',
                    'limit': 1000,
                }
            )
            
            if resp.status_code != 200:
                logger.error(f"Failed to fetch dictionary {attr_id}: {resp.status_code}")
                return {}
            
            data = resp.json()
            value_map = {}
            
            for item in data.get('result', []):
                value_text = item.get('value', '').lower().strip()
                value_id = item.get('id')
                if value_text and value_id:
                    value_map[value_text] = value_id
            
            _DICTIONARY_CACHE[cache_key] = value_map
            logger.info(f"Cached {len(value_map)} values for attribute {attr_id}")
            return value_map
            
    except Exception as e:
        logger.error(f"Error fetching dictionary {attr_id}: {e}")
        return {}


async def _fetch_dictionary_values(dictionary_id: int, category_id: int, type_id: int) -> dict[str, int]:
    """
    从 Ozon API 获取字典值列表
    
    Args:
        dictionary_id: 字典ID（注意：这是attribute_id）
        category_id: 类目ID
        type_id: 类型ID
    
    Returns:
        {value_text: value_id} 映射字典
    """
    cache_key = (dictionary_id, category_id, type_id)
    if cache_key in _DICTIONARY_CACHE:
        return _DICTIONARY_CACHE[cache_key]
    
    if not _OZON_CONFIG:
        logger.warning("Ozon API config not set, cannot fetch dictionary values")
        return {}
    
    try:
        headers = {
            'Client-Id': _OZON_CONFIG['client_id'],
            'Api-Key': _OZON_CONFIG['api_key'],
        }
        
        async with httpx.AsyncClient(timeout=30) as client:
            # 查询字典值
            resp = await client.post(
                'https://api-seller.ozon.ru/v1/description-category/attribute/values',
                headers=headers,
                json={
                    'description_category_id': category_id,
                    'type_id': type_id,
                    'attribute_id': dictionary_id,
                    'language': 'RU',
                    'limit': 1000,
                }
            )
            
            if resp.status_code != 200:
                logger.error(f"Failed to fetch dictionary {dictionary_id}: {resp.status_code}")
                return {}
            
            data = resp.json()
            value_map = {}
            
            for item in data.get('result', []):
                value_text = item.get('value', '').lower().strip()
                value_id = item.get('id')
                if value_text and value_id:
                    value_map[value_text] = value_id
            
            _DICTIONARY_CACHE[cache_key] = value_map
            logger.info(f"Cached {len(value_map)} values for attribute {dictionary_id}")
            return value_map
            
    except Exception as e:
        logger.error(f"Error fetching dictionary {dictionary_id}: {e}")
        return {}


def match_dictionary_value(text_value: str, dictionary_values: dict[str, int]) -> int | None:
    """
    匹配文本值到字典ID
    
    Args:
        text_value: 文本值（如 "для собак"）
        dictionary_values: 字典值映射
    
    Returns:
        匹配的字典ID 或 None
    """
    if not text_value or not dictionary_values:
        return None
    
    text_lower = text_value.lower().strip()
    
    # 精确匹配
    if text_lower in dictionary_values:
        return dictionary_values[text_lower]
    
    # 部分匹配
    for dict_text, dict_id in dictionary_values.items():
        if text_lower in dict_text or dict_text in text_lower:
            return dict_id
    
    return None


class AttributeCategory(Enum):
    """属性类别枚举"""
    IDENTITY = "identity"           # 身份类：品牌、型号、SKU
    DESCRIPTION = "description"     # 描述类：注释、详情
    PHYSICAL = "physical"          # 物理属性：重量、尺寸、颜色
    COMPLIANCE = "compliance"       # 合规类：保质期、保修、认证
    MARKETING = "marketing"         # 营销类：标签、用途
    MEDIA = "media"                # 媒体类：视频、图片
    UNKNOWN = "unknown"


@dataclass
class FillResult:
    """属性填充结果"""
    value: Any
    source: str                    # 来源：product_name, product_desc, default, ocr, etc.
    confidence: float              # 置信度 0.0-1.0
    category: AttributeCategory = AttributeCategory.UNKNOWN
    metadata: dict = field(default_factory=dict)
    is_dictionary: bool = False    # 是否是字典值
    dictionary_id: int | None = None  # 字典值ID（如果is_dictionary=True）


@dataclass
class AttributeRule:
    """属性填充规则定义"""
    name: str                              # 规则名称
    keywords: list[str]                    # 匹配关键词（俄语/英语/中文）
    category: AttributeCategory            # 属性类别
    priority: int = 50                     # 优先级（越高越优先匹配）
    required: bool = False                 # 是否必填
    default_value: Any = None              # 默认值
    extractor: Callable | None = None      # 自定义提取函数
    validator: Callable | None = None      # 验证函数
    description: str = ""                  # 规则描述


# ============================================================================
# 通用属性填充规则定义
# 所有规则基于属性名称关键词匹配，适用于任意类目
# ============================================================================

UNIVERSAL_ATTRIBUTE_RULES: list[AttributeRule] = [
    # -------------------------------------------------------------------------
    # 身份类属性 (Identity)
    # -------------------------------------------------------------------------
    AttributeRule(
        name="brand",
        keywords=["бренд", "brand", "торговая марка", "商标", "品牌"],
        category=AttributeCategory.IDENTITY,
        priority=100,
        required=True,
        default_value="Нет бренда",
        description="品牌 - 跨境卖家默认使用'无品牌'",
    ),
    AttributeRule(
        name="model",
        keywords=["модель", "model", "название модели", "型号", "款号", "货号"],
        category=AttributeCategory.IDENTITY,
        priority=90,
        extractor=lambda p: p.get("sku") or f"PLATFORM-{p.get('id', 'STD')}",
        description="型号 - 从商品SKU或ID生成",
    ),
    AttributeRule(
        name="seller_code",
        keywords=["код продавца", "seller code", "артикул продавца", "卖家代码"],
        category=AttributeCategory.IDENTITY,
        priority=80,
        extractor=lambda p: f"PLATFORM-{p.get('id', 'STD')}",
        description="卖家代码 - 使用商品ID",
    ),
    AttributeRule(
        name="article",
        keywords=["артикул", "article", "item no", "商品编号"],
        category=AttributeCategory.IDENTITY,
        priority=85,
        extractor=lambda p: p.get("sku") or f"ART-{p.get('id', '001')}",
        description="商品编号",
    ),

    # -------------------------------------------------------------------------
    # 描述类属性 (Description)
    # -------------------------------------------------------------------------
    AttributeRule(
        name="annotation",
        keywords=["аннотация", "annotation", "описание товара", "описание", "商品描述", "详情"],
        category=AttributeCategory.DESCRIPTION,
        priority=100,
        required=True,
        description="商品描述 - 内容评级关键字段，需要500+字符",
        extractor="_extract_annotation",
    ),
    AttributeRule(
        name="rich_content",
        keywords=["rich-content", "rich контент", "rich content", "富文本"],
        category=AttributeCategory.DESCRIPTION,
        priority=70,
        description="富文本内容 - JSON格式，暂不自动填充",
    ),
    AttributeRule(
        name="hashtags",
        keywords=["хештеги", "hashtag", "теги", "标签", "#"],
        category=AttributeCategory.MARKETING,
        priority=60,
        extractor="_extract_hashtags",
        description="标签 - 从商品名称提取关键词",
    ),

    # -------------------------------------------------------------------------
    # 物理属性 (Physical)
    # -------------------------------------------------------------------------
    AttributeRule(
        name="weight",
        keywords=["вес", "weight", "масса", "重量", "克"],
        category=AttributeCategory.PHYSICAL,
        priority=90,
        extractor="_extract_weight",
        description="重量 - 从商品数据提取",
    ),
    AttributeRule(
        name="weight_with_package",
        keywords=["вес с упаковкой", "weight with package", "包装重量"],
        category=AttributeCategory.PHYSICAL,
        priority=85,
        extractor="_extract_weight",
        description="包装重量",
    ),
    AttributeRule(
        name="dimensions",
        keywords=["размер", "dimension", "размеры", "габариты", "尺寸", "长宽高"],
        category=AttributeCategory.PHYSICAL,
        priority=85,
        extractor="_extract_dimensions",
        description="尺寸 - 从商品数据提取",
    ),
    AttributeRule(
        name="package_dimensions",
        keywords=["размер упаковки", "package dimensions", "包装尺寸"],
        category=AttributeCategory.PHYSICAL,
        priority=80,
        extractor="_extract_dimensions",
        description="包装尺寸",
    ),
    AttributeRule(
        name="color",
        keywords=["цвет", "color", "цвет товара", "颜色"],
        category=AttributeCategory.PHYSICAL,
        priority=75,
        extractor="_extract_color",
        default_value="Разноцветный",
        description="颜色 - 从商品提取或默认多色",
    ),
    AttributeRule(
        name="color_name",
        keywords=["название цвета", "color name", "颜色名称"],
        category=AttributeCategory.PHYSICAL,
        priority=70,
        extractor="_extract_color",
        default_value="многоцветный",
        description="颜色名称",
    ),
    AttributeRule(
        name="material",
        keywords=["материал", "material", "состав", "材质", "材料"],
        category=AttributeCategory.PHYSICAL,
        priority=80,
        extractor="_extract_material",
        default_value="Другой",
        description="材质 - 从商品提取或默认",
    ),

    # -------------------------------------------------------------------------
    # 合规类属性 (Compliance)
    # -------------------------------------------------------------------------
    AttributeRule(
        name="country",
        keywords=["страна", "country", "изготовитель", "происхождение", "产地", "制造国"],
        category=AttributeCategory.COMPLIANCE,
        priority=85,
        default_value="Китай",
        description="制造国 - 默认中国",
    ),
    AttributeRule(
        name="expiry_days",
        keywords=["срок годности", "expiry", "shelf life", "保质期", "有效期"],
        category=AttributeCategory.COMPLIANCE,
        priority=70,
        default_value="365",
        description="保质期天数",
    ),
    AttributeRule(
        name="warranty",
        keywords=["гарантия", "warranty", "保修", "质保"],
        category=AttributeCategory.COMPLIANCE,
        priority=65,
        default_value="14 дней",
        description="保修期 - 默认14天",
    ),
    AttributeRule(
        name="marking_code",
        keywords=["маркировка", "marking code", "код маркировки", "标记码"],
        category=AttributeCategory.COMPLIANCE,
        priority=60,
        default_value="false",
        description="是否需要标记码",
    ),
    AttributeRule(
        name="adult_18plus",
        keywords=["18+", "adult", "признак 18", "成人", "年龄限制"],
        category=AttributeCategory.COMPLIANCE,
        priority=60,
        default_value="false",
        description="18+标识",
    ),
    AttributeRule(
        name="hs_code",
        keywords=["тн вэд", "hs code", "тнвэд", "海关编码", "税号"],
        category=AttributeCategory.COMPLIANCE,
        priority=50,
        description="海关编码 - 需要专业填写，不自动填充",
    ),

    # -------------------------------------------------------------------------
    # 营销类属性 (Marketing)
    # -------------------------------------------------------------------------
    AttributeRule(
        name="for_pets",
        keywords=["предназначено для", "для животных", "для питомцев", "适用", "用途", "宠物"],
        category=AttributeCategory.MARKETING,
        priority=85,
        extractor="_extract_pet_usage",
        description="宠物用途 - 从商品提取",
    ),
    AttributeRule(
        name="purpose",
        keywords=["назначение", "purpose", "用途", "目的"],
        category=AttributeCategory.MARKETING,
        priority=75,
        default_value="для повседневного использования",
        description="用途目的",
    ),
    AttributeRule(
        name="place",
        keywords=["место", "place", "для игр", "场所", "场景"],
        category=AttributeCategory.MARKETING,
        priority=65,
        default_value="дом",
        description="使用场所",
    ),
    AttributeRule(
        name="features",
        keywords=["особенности", "features", "особенность", "特点", "特色"],
        category=AttributeCategory.MARKETING,
        priority=60,
        default_value="практичный",
        description="产品特点",
    ),
    AttributeRule(
        name="toy_type",
        keywords=["вид игрушки", "toy type", "игрушк", "玩具类型"],
        category=AttributeCategory.MARKETING,
        priority=70,
        default_value="аксессуар",
        description="玩具类型",
    ),

    # -------------------------------------------------------------------------
    # 数量/包装类属性
    # -------------------------------------------------------------------------
    AttributeRule(
        name="quantity",
        keywords=["единиц", "quantity", "количество", "units", "数量", "件数"],
        category=AttributeCategory.PHYSICAL,
        priority=90,
        default_value="1",
        description="单位数量",
    ),
    AttributeRule(
        name="package_count",
        keywords=["количество упаковок", "package count", "包装数量"],
        category=AttributeCategory.PHYSICAL,
        priority=70,
        default_value="1",
        description="包装数量",
    ),
    AttributeRule(
        name="package_type",
        keywords=["упаковка", "package", "пакет", "包装类型"],
        category=AttributeCategory.PHYSICAL,
        priority=75,
        default_value="Пластиковый пакет",
        description="包装类型",
    ),
    AttributeRule(
        name="contents",
        keywords=["комплектация", "contents", "в комплекте", "配件", "清单"],
        category=AttributeCategory.PHYSICAL,
        priority=70,
        default_value="1 штука",
        description="配件清单",
    ),

    # -------------------------------------------------------------------------
    # 媒体类属性 (Media)
    # -------------------------------------------------------------------------
    AttributeRule(
        name="video",
        keywords=["видео", "video", "视频"],
        category=AttributeCategory.MEDIA,
        priority=80,
        description="视频链接 - 需要手动添加，不自动填充",
    ),
    AttributeRule(
        name="images",
        keywords=["изображения", "images", "图片"],
        category=AttributeCategory.MEDIA,
        priority=80,
        description="图片 - 通过单独API处理",
    ),

    # -------------------------------------------------------------------------
    # 文件类属性
    # -------------------------------------------------------------------------
    AttributeRule(
        name="document",
        keywords=["документ", "document", "pdf", "файл", "文件", "说明书"],
        category=AttributeCategory.COMPLIANCE,
        priority=50,
        description="文档文件 - 不自动填充",
    ),

    # -------------------------------------------------------------------------
    # 类型属性
    # -------------------------------------------------------------------------
    AttributeRule(
        name="type",
        keywords=["тип", "type", "类型", "种类"],
        category=AttributeCategory.IDENTITY,
        priority=95,
        required=True,
        description="商品类型 - 使用 Ozon type_id",
    ),
    AttributeRule(
        name="name_field",
        keywords=["название", "name", "名称字段", "标题字段"],
        category=AttributeCategory.DESCRIPTION,
        priority=90,
        extractor=lambda p: p.get("name", ""),
        description="名称字段 - 使用商品名称",
    ),
    AttributeRule(
        name="combine_products",
        keywords=["объединить", "combine", "合并", "相似商品"],
        category=AttributeCategory.MARKETING,
        priority=50,
        description="合并相似商品 - 不自动填充",
    ),
    AttributeRule(
        name="guarantee_period",
        keywords=["гарантийный срок", "guarantee period", "保修期限", "质保期"],
        category=AttributeCategory.COMPLIANCE,
        priority=70,
        default_value="14 дней",
        description="保修期限",
    ),
]


# ============================================================================
# 属性值提取函数
# ============================================================================

def _extract_annotation(product: dict, attr_info: dict) -> FillResult:
    """提取商品描述（Аннотация）- Ozon 只接受俄语/英语"""
    desc = product.get("rich_description", "") or product.get("description", "")
    title_ru = product.get("title_ru_seo", "")
    
    # Ozon 要求描述必须是俄语或英语，不能有中文
    # 如果没有俄语描述，生成默认俄语描述
    if desc:
        # 清理 HTML 标签
        clean_desc = re.sub(r'<[^>]+>', ' ', desc)
        clean_desc = ' '.join(clean_desc.split())
        
        # 检查是否包含中文
        if re.search(r'[\u4e00-\u9fa5]', clean_desc):
            # 有中文，生成俄语替代
            clean_desc = "Качественный продукт для повседневного использования. Практичный и надежный. Подходит для всех家庭成员."
        else:
            # 无中文，使用原描述
            if len(clean_desc) < 500:
                clean_desc = f"{clean_desc}. Высококачественный продукт. Надежный и долговечный. Подходит для ежедневного использования."
    else:
        # 无描述，生成俄语默认描述
        clean_desc = "Качественный продукт для повседневного использования. Практичный и надежный. Высокое качество и безопасность."
    
    # 如果有俄语标题，添加到描述开头
    if title_ru and not re.search(r'[\u4e00-\u9fa5]', title_ru):
        clean_desc = f"{title_ru}. {clean_desc}"
    
    return FillResult(
        value=clean_desc[:1000],
        source="generated_russian",
        confidence=0.95,
        category=AttributeCategory.DESCRIPTION,
    )


def _extract_weight(product: dict, attr_info: dict) -> FillResult:
    """提取重量"""
    weight = product.get("weight_g") or product.get("weight") or 100
    return FillResult(
        value=str(int(weight)),
        source="product_data",
        confidence=0.95,
        category=AttributeCategory.PHYSICAL,
    )


def _extract_dimensions(product: dict, attr_info: dict) -> FillResult:
    """提取尺寸"""
    length = product.get("length_cm") or product.get("length") or 20
    width = product.get("width_cm") or product.get("width") or 15
    height = product.get("height_cm") or product.get("height") or 5
    
    return FillResult(
        value=f"{length} x {width} x {height}",
        source="product_data",
        confidence=0.95,
        category=AttributeCategory.PHYSICAL,
    )


def _extract_color(product: dict, attr_info: dict) -> FillResult:
    """提取颜色"""
    source_text = f"{product.get('name', '')} {product.get('description', '')}"
    
    # 颜色映射表
    color_map = [
        # (中文, 俄语, 英语)
        ("红", "красный", "red"),
        ("蓝", "синий", "blue"),
        ("绿", "зеленый", "green"),
        ("黑", "черный", "black"),
        ("白", "белый", "white"),
        ("黄", "желтый", "yellow"),
        ("橙", "оранжевый", "orange"),
        ("粉", "розовый", "pink"),
        ("紫", "фиолетовый", "purple"),
        ("灰", "серый", "gray"),
        ("棕", "коричневый", "brown"),
        ("金", "золотой", "gold"),
        ("银", "серебряный", "silver"),
    ]
    
    for cn, ru, en in color_map:
        if cn in source_text or en in source_text.lower():
            return FillResult(
                value=ru,
                source="product_text_extraction",
                confidence=0.85,
                category=AttributeCategory.PHYSICAL,
            )
    
    return FillResult(
        value="Разноцветный",
        source="default",
        confidence=0.6,
        category=AttributeCategory.PHYSICAL,
    )


def _extract_material(product: dict, attr_info: dict) -> FillResult:
    """提取材质"""
    source_text = f"{product.get('name', '')} {product.get('description', '')}"
    
    # 材质映射表
    material_map = [
        ("塑料", "пластик", "plastic"),
        ("硅胶", "силикон", "silicone"),
        ("金属", "металл", "metal"),
        ("木", "дерево", "wood"),
        ("布", "ткань", "fabric"),
        ("棉", "хлопок", "cotton"),
        ("涤纶", "полиэстер", "polyester"),
        ("尼龙", "нейлон", "nylon"),
        ("橡胶", "резина", "rubber"),
        ("玻璃", "стекло", "glass"),
        ("陶瓷", "керамика", "ceramic"),
        ("皮革", "кожа", "leather"),
    ]
    
    for cn, ru, en in material_map:
        if cn in source_text or en in source_text.lower():
            return FillResult(
                value=ru,
                source="product_text_extraction",
                confidence=0.85,
                category=AttributeCategory.PHYSICAL,
            )
    
    return FillResult(
        value="Другой",
        source="default",
        confidence=0.6,
        category=AttributeCategory.PHYSICAL,
    )


def _extract_pet_usage(product: dict, attr_info: dict) -> FillResult:
    """提取宠物用途"""
    source_text = f"{product.get('name', '')} {product.get('description', '')}".lower()
    
    usages = []
    if "狗" in source_text or "dog" in source_text or "собак" in source_text:
        usages.append("для собак")
    if "猫" in source_text or "cat" in source_text or "кошек" in source_text:
        usages.append("для кошек")
    if "鸟" in source_text or "bird" in source_text or "птиц" in source_text:
        usages.append("для птиц")
    if "兔" in source_text or "rabbit" in source_text or "кролик" in source_text:
        usages.append("для кроликов")
    
    if usages:
        return FillResult(
            value=", ".join(usages),
            source="product_text_extraction",
            confidence=0.85,
            category=AttributeCategory.MARKETING,
        )
    
    return FillResult(
        value="для всех животных",
        source="default",
        confidence=0.6,
        category=AttributeCategory.MARKETING,
    )


def _extract_hashtags(product: dict, attr_info: dict) -> FillResult:
    """提取标签 - Ozon 要求只使用字母、数字、#和_"""
    name = product.get("name", "")
    
    # 生成合规的标签
    # Ozon 要求：只允许字母、数字、#、_，用空格分隔
    tags = []
    
    if name:
        # 从名称提取关键词，转换为合规格式
        words = re.findall(r'[a-zA-Zа-яА-ЯёЁ]+', name)
        for word in words[:3]:
            if len(word) > 2:
                tags.append(f"#{word}")
    
    if tags:
        return FillResult(
            value=" ".join(tags),  # 用空格分隔
            source="product_name_extraction",
            confidence=0.7,
            category=AttributeCategory.MARKETING,
        )
    
    # 默认使用通用标签
    return FillResult(
        value="#product #товар",
        source="default",
        confidence=0.5,
        category=AttributeCategory.MARKETING,
    )


# 提取函数映射
EXTRACTOR_FUNCTIONS = {
    "_extract_annotation": _extract_annotation,
    "_extract_weight": _extract_weight,
    "_extract_dimensions": _extract_dimensions,
    "_extract_color": _extract_color,
    "_extract_material": _extract_material,
    "_extract_pet_usage": _extract_pet_usage,
    "_extract_hashtags": _extract_hashtags,
}


# ============================================================================
# 核心匹配引擎
# ============================================================================

def match_attribute_rule(attr_name: str, attr_id: int = 0) -> AttributeRule | None:
    """
    根据属性名称匹配合适的填充规则
    
    Args:
        attr_name: 属性名称（俄语）
        attr_id: 属性ID（可选，用于优先级调整）
    
    Returns:
        匹配的 AttributeRule 或 None
    """
    if not attr_name:
        return None
    
    name_lower = attr_name.lower()
    matched_rules = []
    
    for rule in UNIVERSAL_ATTRIBUTE_RULES:
        for keyword in rule.keywords:
            if keyword.lower() in name_lower:
                matched_rules.append((rule, len(keyword)))  # 关键词越长匹配越精确
                break
    
    if not matched_rules:
        return None
    
    # 按匹配精度（关键词长度）和优先级排序
    matched_rules.sort(key=lambda x: (x[1], x[0].priority), reverse=True)
    return matched_rules[0][0]


def fill_attribute_value(
    rule: AttributeRule,
    product: dict,
    attr_info: dict,
) -> FillResult | None:
    """
    根据规则填充属性值
    
    Args:
        rule: 属性填充规则
        product: 商品数据字典
        attr_info: 属性元数据（来自 Ozon API）
    
    Returns:
        FillResult 或 None（如果无法填充）
    """
    # 1. 如果有自定义提取函数，优先使用
    if rule.extractor:
        if isinstance(rule.extractor, str):
            # 字符串引用，从映射表获取
            extractor_func = EXTRACTOR_FUNCTIONS.get(rule.extractor)
            if extractor_func:
                return extractor_func(product, attr_info)
        elif callable(rule.extractor):
            # 直接的函数引用
            try:
                result = rule.extractor(product)
                if result:
                    if isinstance(result, FillResult):
                        return result
                    return FillResult(
                        value=result,
                        source="custom_extractor",
                        confidence=0.9,
                        category=rule.category,
                    )
            except Exception as e:
                logger.warning(f"Extractor failed for {rule.name}: {e}")
    
    # 2. 使用默认值
    if rule.default_value is not None:
        return FillResult(
            value=rule.default_value,
            source="default",
            confidence=0.7 if rule.required else 0.5,
            category=rule.category,
        )
    
    return None


def get_fill_statistics(filled_attrs: dict, total_attrs: int) -> dict:
    """
    生成填充统计报告
    
    Args:
        filled_attrs: 已填充的属性字典
        total_attrs: 总属性数量
    
    Returns:
        统计报告字典
    """
    filled_count = len([v for k, v in filled_attrs.items() if not k.startswith("_") and v])
    fill_rate = filled_count / total_attrs if total_attrs > 0 else 0
    
    # 按类别统计
    by_category = {}
    for key, value in filled_attrs.items():
        if key.startswith("_"):
            continue
        category = filled_attrs.get("_categories", {}).get(key, "unknown")
        by_category[category] = by_category.get(category, 0) + 1
    
    return {
        "filled_count": filled_count,
        "total_attributes": total_attrs,
        "fill_rate": f"{fill_rate:.1%}",
        "fill_rate_decimal": fill_rate,
        "target_70_percent": int(total_attrs * 0.7),
        "target_reached": fill_rate >= 0.7,
        "by_category": by_category,
        "estimated_rating": _estimate_content_rating(fill_rate),
    }


def _estimate_content_rating(fill_rate: float) -> dict:
    """
    根据填充率估算内容评级
    
    Args:
        fill_rate: 属性填充率 (0.0-1.0)
    
    Returns:
        评级估算字典
    """
    # Ozon 内容评级结构：
    # - Медиа: 45分 (图片+视频)
    # - Текстовое описание: 25分 (Аннотация)
    # - Остальные атрибуты: 30分 (属性填充率)
    
    # 假设：
    # - 图片有4张，得30分
    # - Аннотация 已填充，得25分
    # - 属性填充率决定属性得分
    
    media_score = 30  # 假设4张图片
    text_score = 25   # 假设描述已填充
    
    if fill_rate >= 0.7:
        attr_score = 30
    elif fill_rate >= 0.5:
        attr_score = 25
    elif fill_rate >= 0.15:
        attr_score = 15
    else:
        attr_score = 5
    
    total = media_score + text_score + attr_score
    
    return {
        "media": {"score": media_score, "max": 45, "note": "需要8+图片或视频达到满分"},
        "text": {"score": text_score, "max": 25, "note": "描述500+字符可达满分"},
        "attributes": {"score": attr_score, "max": 30, "note": f"填充率{fill_rate:.0%}"},
        "total_estimated": total,
        "max_possible": 100,
    }


# ============================================================================
# 批量填充接口
# ============================================================================

def autofill_attributes_universal(
    product: dict,
    attributes_metadata: list[dict],
    existing_attrs: dict | None = None,
    fill_target_rate: float = 0.7,
    category_id: int = 0,
    type_id: int = 0,
) -> tuple[dict, dict]:
    """
    通用属性自动填充主入口
    
    Args:
        product: 商品数据字典
        attributes_metadata: 来自 Ozon API 的属性元数据列表
        existing_attrs: 已有的属性值（会被保留）
        fill_target_rate: 目标填充率
        category_id: 类目ID（用于查询字典值）
        type_id: 类型ID（用于查询字典值）
    
    Returns:
        (filled_attrs, report) 元组
    """
    result = dict(existing_attrs or {})
    report = {
        "filled_by_rule": [],
        "preserved": [],
        "unmatched": [],
        "skipped": [],
        "dictionary_errors": [],
        "categories": {},
    }
    
    total_attrs = len(attributes_metadata)
    logger.info(f"Starting universal attribute fill for {total_attrs} attributes")
    
    for attr_info in attributes_metadata:
        attr_id = attr_info.get("id")
        attr_id_str = str(attr_id)
        attr_name = attr_info.get("name", "")
        is_required = attr_info.get("is_required", False)
        dictionary_id = attr_info.get("dictionary_id", 0)
        is_dictionary = dictionary_id > 0
        
        # 如果已有值且有效，保留
        if attr_id_str in result and result[attr_id_str]:
            report["preserved"].append({
                "id": attr_id,
                "name": attr_name,
                "source": "existing",
            })
            continue
        
        # 匹配规则
        rule = match_attribute_rule(attr_name, attr_id)
        
        if rule:
            # 根据规则填充
            fill_result = fill_attribute_value(rule, product, attr_info)
            
            if fill_result:
                # 如果是字典类型属性，需要转换文本值为字典ID
                if is_dictionary and category_id and type_id:
                    text_value = str(fill_result.value)
                    
                    # 同步查询字典值
                    dict_values = _fetch_dictionary_values_sync(attr_id, category_id, type_id)
                    
                    if dict_values:
                        # 尝试匹配字典值
                        matched_id = match_dictionary_value(text_value, dict_values)
                        
                        if matched_id:
                            result[attr_id_str] = matched_id
                            report["filled_by_rule"].append({
                                "id": attr_id,
                                "name": attr_name,
                                "rule": rule.name,
                                "source": fill_result.source,
                                "confidence": fill_result.confidence,
                                "dictionary_matched": True,
                                "text_value": text_value,
                                "dictionary_id": matched_id,
                            })
                        else:
                            # 无法匹配字典值
                            report["dictionary_errors"].append({
                                "id": attr_id,
                                "name": attr_name,
                                "text_value": text_value,
                                "available_values": list(dict_values.keys())[:10],
                            })
                            continue
                    else:
                        # 无法获取字典值列表，记录错误
                        report["dictionary_errors"].append({
                            "id": attr_id,
                            "name": attr_name,
                            "reason": "failed_to_fetch_dictionary",
                        })
                        continue
                else:
                    # 非字典类型，直接使用文本值
                    result[attr_id_str] = fill_result.value
                    report["filled_by_rule"].append({
                        "id": attr_id,
                        "name": attr_name,
                        "rule": rule.name,
                        "source": fill_result.source,
                        "confidence": fill_result.confidence,
                    })
                
                report["categories"][attr_id_str] = fill_result.category.value
            else:
                report["skipped"].append({
                    "id": attr_id,
                    "name": attr_name,
                    "reason": "rule_returned_none",
                })
        else:
            # 没有匹配的规则
            report["unmatched"].append({
                "id": attr_id,
                "name": attr_name,
                "required": is_required,
            })
    
    # 生成统计
    stats = get_fill_statistics(result, total_attrs)
    report["statistics"] = stats
    
    logger.info(f"Attribute fill complete: {stats['fill_rate']} (target: {fill_target_rate:.0%})")
    
    return result, report
