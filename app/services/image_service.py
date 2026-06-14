# -*- coding: utf-8 -*-
"""
Ozon 视觉策略生成器
=====================================
基于 Gemini 生图的商品主图/附图视觉方案生成

核心逻辑:
  1. 分析商品品类→匹配最佳场景模板
  2. 生成完整 Gemini Prompt（6维度结构化）
  3. 生成合规俄语卖点文案（信息图表用）
  4. 图位推荐 + 合规校验 + Alt文本

4大场景模板（源自研究报告）:
  场景1: 温馨居家 — 宠物窝/毛绒玩具/室内用品
  场景2: 天然食材 — 猫粮/狗粮/零食/保健品
  场景3: 户外探险 — 牵引绳/便携碗/户外装备
  场景4: 极简科技 — 智能喂食器/自动猫砂盆/科技产品

输出直接可用于 Gemini 2.5 Flash / Nano Banana Pro
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import re
import json
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger("services.image_service")

try:
    from PIL import Image
    import io
    import requests
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


@dataclass
class SlotVisualStrategy:
    """单个图位的视觉策略"""
    slot: str                    # main/gallery1/...
    title: str                   # 图位中文名
    scenario: str                # 匹配的场景
    prompt: str                  # Gemini Prompt
    selling_points: List[str]    # 俄语卖点文案（≤2条）
    reference_hint: str          # 参考图建议
    alt_text: str                # SEO alt文本
    warnings: List[str] = field(default_factory=list)
    required: bool = False


@dataclass
class ImageStrategyResult:
    """完整视觉策略输出"""
    product_name: str = ""
    category: str = ""
    matched_scenario: str = ""
    scenario_description: str = ""
    slots: list = field(default_factory=list)
    global_warnings: list = field(default_factory=list)
    generated_at: str = ""


# ══════════════════════════════════════════════════════════
# 场景定义（基于研究报告）
# ══════════════════════════════════════════════════════════

SCENARIOS = {
    "cozy_indoor": {
        "name": "温馨居家",
        "name_ru": "Уютный дом",
        "description": "适用于宠物窝垫、毛绒玩具、室内除味喷雾等，传递安全感与温馨氛围",
        "target_products": ["窝", "垫", "毛绒", "玩具", "喷雾", "除味", "室内", "лежанка", "домик", "игрушка"],
        "prompt_template": """Upload: [PRODUCT_IMAGE]

Generate a professional e-commerce lifestyle photography shot of this exact [PRODUCT_NAME], seamlessly integrated into a warm, contemporary living room setting.

The product is placed securely on a clean, light-colored wooden floor, right next to a soft, thick-pile white rug. The emotional tone is cozy, safe, and inviting.

The scene is illuminated by soft, golden morning sunlight streaming gently through an off-camera large window on the right, casting long, realistic, gentle shadows toward the left. The background features slightly out-of-focus modern minimalist home decor, perhaps a corner of a beige sofa.

Keep the product completely IDENTICAL to the uploaded image in shape, materials, intricate textures, and accurate color. Do not morph the product.

Captured with an 85mm portrait lens, shallow depth of field (f/2.8) to blur the background into a creamy bokeh, high resolution, 8k, photorealistic commercial standard.

Purposefully leave a large, clean negative space on the upper left quadrant. In this negative space, perfectly render the exact Russian text: '[SELLING_POINT_1]' and '[SELLING_POINT_2]'.

The text must be rendered in a bold, modern, highly readable sans-serif Cyrillic font. The text color should be in high contrast with the background, arranged in a clean, professional e-commerce infographic layout. Do not generate any random or misspelled letters.

Aspect ratio 3:4.""",
        "reference_hint": "上传一张白底抠图产品图（PNG透明背景最佳），确保边缘清晰"
    },
    "food_ingredients": {
        "name": "天然食材",
        "name_ru": "Натуральные продукты",
        "description": "适用于猫粮、狗粮、零食、营养保健品，强调新鲜天然与高品质",
        "target_products": ["粮", "食", "零食", "罐头", "保健", "营养", "корм", "лакомство", "консервы", "витамины"],
        "prompt_template": """Upload: [PRODUCT_IMAGE]

High-end, mouth-watering commercial product photography of this exact [PRODUCT_NAME].

The product stands prominently on a dark, rustic wooden kitchen table with deep textures. Elegantly and naturally scattered around the base of the product are fresh, raw ingredients signifying premium quality: [INGREDIENTS].

The lighting is sophisticated soft, diffused studio lighting from directly above and slightly forward, perfectly highlighting the micro-textures of both the raw ingredients and the product packaging, eliminating harsh reflections.

Dark, moody, premium culinary aesthetic. Shot with a 100mm macro lens, tack-sharp focus on the product and immediate ingredients, with the background falling off into deep, smooth shadows. Highly realistic, appetizing, 8k resolution.

Maintain absolute fidelity to the uploaded product design. Ensure there is completely empty, dark space on the top side of the frame. In this negative space, perfectly render the exact Russian text: '[SELLING_POINT_1]' and '[SELLING_POINT_2]'.

The text must be rendered in a bold, modern, highly readable sans-serif Cyrillic font in pure white color to stand out against the dark background.

Aspect ratio 3:4.""",
        "reference_hint": "上传产品包装正面高清图，如有食材成分特写图可一并上传"
    },
    "outdoor_adventure": {
        "name": "户外探险",
        "name_ru": "Активный отдых",
        "description": "适用于牵引绳、便携水杯、拾便袋、户外服饰等，突出耐用性与户外场景",
        "target_products": ["牵引", "绳", "背包", "水杯", "便携", "拾便", "户外", "поводок", "шлейка", "поилка", "сумка"],
        "prompt_template": """Upload: [PRODUCT_IMAGE]

Dynamic, high-energy outdoor lifestyle product photography of this exact [PRODUCT_NAME].

The product is resting naturally on a clean, textured concrete path in the middle of a bright, lush green city park. In the heavily blurred background, there is a subtle but recognizable silhouette of a happy, energetic dog running on the grass.

The lighting is bright, crisp mid-day daylight with sunny weather, creating sharp, natural drop shadows that emphasize the product's durable materials.

Captured with a high-end DSLR camera using a 35mm wide-angle lens, positioned at a low angle shot looking slightly up at the product to make it appear robust, durable, and heroic.

High contrast, vibrant and punchy colors, commercial outdoor lifestyle aesthetic. Keep product details strictly unchanged from the reference.

Leave a vast area of clear blue sky or out-of-focus green grass at the top of the frame. In this area, perfectly render the exact Russian text: '[SELLING_POINT_1]' and '[SELLING_POINT_2]'.

The text must be rendered in a bold, modern, highly readable sans-serif Cyrillic font, arranged in a clean, professional e-commerce infographic layout.

Aspect ratio 3:4.""",
        "reference_hint": "上传产品45度角户外感白底图"
    },
    "minimalist_tech": {
        "name": "极简科技",
        "name_ru": "Минимализм и технологии",
        "description": "适用于智能喂食器、自动猫砂盆、高级美容工具等，传递专业与科技感",
        "target_products": ["智能", "自动", "喂食", "猫砂", "饮水", "美容", "剪", "梳", "электро", "автомат", "поилка", "туалет"],
        "prompt_template": """Upload: [PRODUCT_IMAGE]

Ultra-minimalist and futuristic product photography of this exact [PRODUCT_NAME].

The product is standing perfectly upright on a pristine, flawless white marble podium against a soft pastel [COLOR] seamless background.

The composition is clean, geometric, and perfectly balanced. Dramatic but soft studio spotlighting angled from the top left corner, creating a distinct, crisp drop shadow to the bottom right.

Absolutely no clutter, highly sterile, clean, and premium look, tailored for high-end pet technology e-commerce.

Shot with a 100mm lens, tack sharp edge-to-edge focus, photorealistic, 8k resolution.

Generous, pure negative space encompassing the top and left sides of the object. In this negative space, perfectly render the exact Russian text: '[SELLING_POINT_1]' and '[SELLING_POINT_2]'.

The text must be rendered in a bold, modern, highly readable sans-serif Cyrillic font. The text color should be in high contrast with the background, arranged in a clean, professional e-commerce infographic layout.

Aspect ratio 3:4.""",
        "reference_hint": "上传正面高清产品图，纯白背景最佳"
    }
}

# ══════════════════════════════════════════════════════════
# 合规俄语卖点库（信息图表用）
# ══════════════════════════════════════════════════════════

SELLING_POINTS = {
    # 通用卖点（适用于多品类）
    "通用": [
        ("Безопасно", "安全无害"),
        ("Надежно", "可靠耐用"),
        ("Удобно", "方便实用"),
        ("Проверено", "经过检验"),
        ("Сертифицировано", "已认证"),
    ],
    # 宠物类卖点
    "宠物": [
        ("100% Натурально", "100%天然"),
        ("Без химии", "无化学添加"),
        ("Гипоаллергенно", "低敏"),
        ("Водонепроницаемый", "防水"),
        ("Антивандальный", "防破坏"),
        ("Тихий", "静音"),
        ("Экологичный", "环保"),
        ("Складной", "可折叠"),
        ("Прочный", "耐用"),
    ],
    # 食品类卖点
    "食品": [
        ("100% Мясо", "100%纯肉"),
        ("Без зерна", "无谷物"),
        ("Без ГМО", "无转基因"),
        ("Натуральные ингредиенты", "天然成分"),
        ("Свежий", "新鲜"),
    ],
    # 猫类定向
    "猫": [
        ("Для кошек", "适合猫咪"),
        ("Любимый кошками", "猫咪最爱"),
        ("Мягкий", "柔软舒适"),
    ],
    # 狗类定向
    "狗": [
        ("Для собак", "适合狗狗"),
        ("Для активных собак", "适合活跃犬"),
        ("Износостойкий", "耐磨"),
    ],
}

# 违禁词（信息图表中禁止出现）
FORBIDDEN_WORDS = [
    "лучший", "идеальный", "невероятный", "супер", "топ",
    "хит", "бестселлер", "скидка", "распродажа", "акция",
    "бесплатно", "дешевый",
    "купить", "заказать", "позвоните", "напишите",
]


class VisualStrategyGenerator:
    """
    Ozon 视觉策略生成器

    输出可直接复制到 Gemini 2.5 Flash / Nano Banana Pro 的生图方案
    """

    def __init__(self):
        pass

    def generate(
        self,
        product_name: str,
        category: str,
        features: List[str] = None,
        title_ru: str = "",
        pet_type: str = "",      # cat/dog
    ) -> ImageStrategyResult:
        """
        生成完整视觉方案

        Args:
            product_name: 中文商品名
            category: 品类
            features: 商品特性
            title_ru: 俄文标题
            pet_type: cat 或 dog

        Returns:
            ImageStrategyResult — 包含每个图位的 Prompt + 卖点
        """
        features = features or []
        product_text = f"{product_name} {category} {' '.join(features)}".lower()

        result = ImageStrategyResult(
            product_name=product_name,
            category=category,
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        # 1. 匹配场景
        scenario_key, scenario = self._match_scenario(product_text, category)
        result.matched_scenario = scenario_key
        result.scenario_description = scenario["description"]

        # 2. 生成本场景合规卖点
        selling_points = self._generate_selling_points(product_text, category, pet_type, features)

        # 3. 替换模板变量
        prompt = self._fill_prompt(scenario["prompt_template"], product_name, selling_points, features, category)

        # 4. 生成各图位策略
        slots = self._generate_slots(scenario_key, scenario, prompt, selling_points, product_name, title_ru, category)
        result.slots = slots

        # 5. 全局警告
        result.global_warnings = self._check_warnings(category, features, title_ru)

        return result

    def _match_scenario(self, product_text: str, category: str) -> Tuple[str, Dict]:
        """匹配最佳场景"""
        best_match = "cozy_indoor"  # 默认
        best_score = 0

        for key, scenario in SCENARIOS.items():
            score = 0
            for kw in scenario["target_products"]:
                if kw in product_text:
                    score += 2
                if kw in category.lower():
                    score += 3  # 品类匹配权重更高
            if score > best_score:
                best_score = score
                best_match = key

        return best_match, SCENARIOS[best_match]

    def _generate_selling_points(
        self,
        product_text: str,
        category: str,
        pet_type: str,
        features: List[str],
    ) -> List[str]:
        """生成合规俄语卖点（≤2条）"""
        candidates = []

        # 匹配品类卖点
        for pool_key, points in SELLING_POINTS.items():
            if pool_key in ["通用"]:
                candidates.extend(points)
            elif pool_key == "宠物" and ("宠物" in category or "宠物" in product_text):
                candidates.extend(points)
            elif pool_key == "食品" and any(w in category for w in ["粮", "食", "零食", "корм"]):
                candidates.extend(points)
            elif pool_key == "猫" and (pet_type == "cat" or "猫" in product_text or "кошк" in category.lower()):
                candidates.extend(points)
            elif pool_key == "狗" and (pet_type == "dog" or "狗" in product_text or "собак" in category.lower()):
                candidates.extend(points)

        # 按特性匹配
        from app.services.content_generator import CN_TO_RU_DICT
        for f in features:
            ru = CN_TO_RU_DICT.get(f, "").lower()
            for pool_key, points in SELLING_POINTS.items():
                for ru_text, cn_text in points:
                    if ru and ru_text.lower().startswith(ru[:3]):
                        if (ru_text, cn_text) not in candidates:
                            candidates.append((ru_text, cn_text))

        # 去重 + 取前2
        seen = set()
        unique = []
        for ru_text, cn_text in candidates:
            if ru_text not in seen:
                seen.add(ru_text)
                unique.append(ru_text)

        return unique[:2] or ["Надежно", "Удобно"]  # fallback

    def _fill_prompt(
        self,
        template: str,
        product_name: str,
        selling_points: List[str],
        features: List[str],
        category: str,
    ) -> str:
        """填充模板变量"""
        result = template
        result = result.replace("[PRODUCT_NAME]", product_name)
        result = result.replace("[SELLING_POINT_1]", selling_points[0] if len(selling_points) > 0 else "Качественный")
        result = result.replace("[SELLING_POINT_2]", selling_points[1] if len(selling_points) > 1 else "Надежный")

        # 食材场景需要食材描述
        ingredients = self._guess_ingredients(features, category)
        result = result.replace("[INGREDIENTS]", ingredients)

        # 极简科技场景需要背景色
        bg_color = self._guess_bg_color(category)
        result = result.replace("[COLOR]", bg_color)

        return result

    def _guess_ingredients(self, features: List[str], category: str) -> str:
        """猜测食品类场景的食材描述"""
        from app.services.content_generator import CN_TO_RU_DICT

        cn_map = {
            "猫粮": "fresh salmon and chicken", "狗粮": "fresh beef and chicken",
            "零食": "freeze-dried meat", "罐头": "juicy meat chunks",
        }
        for key, val in cn_map.items():
            if key in category:
                return val

        for f in features:
            ru = CN_TO_RU_DICT.get(f, "").lower()
            if "мяс" in ru:
                return "fresh raw beef"
            if "рыб" in ru:
                return "fresh pink salmon"
            if "куриц" in ru:
                return "fresh chicken breast"
        return "fresh premium ingredients"

    def _guess_bg_color(self, category: str) -> str:
        """猜测极简科技场景背景色"""
        color_map = {
            "猫": "mint green", "狗": "light slate blue",
            "宠物": "soft pink", "default": "light gray",
        }
        for key, val in color_map.items():
            if key in category:
                return val
        return color_map["default"]

    def _generate_slots(
        self,
        scenario_key: str,
        scenario: Dict,
        base_prompt: str,
        selling_points: List[str],
        product_name: str,
        title_ru: str,
        category: str,
    ) -> List[SlotVisualStrategy]:
        """生成各图位视觉策略"""
        slots = []

        # 主图
        main_prompt = base_prompt
        main_alt = f"{title_ru or product_name} — {scenario['name_ru']}, фото на белом фоне"
        slots.append(SlotVisualStrategy(
            slot="main",
            title="主图",
            scenario=scenario_key,
            prompt=main_prompt,
            selling_points=selling_points,
            reference_hint=scenario["reference_hint"],
            alt_text=main_alt,
            required=True,
        ))

        # 副图1：不同角度
        gallery1_prompt = self._gallery_prompt(scenario_key, product_name, "другой ракурс", selling_points)
        slots.append(SlotVisualStrategy(
            slot="gallery1", title="副图-多角度",
            scenario=scenario_key, prompt=gallery1_prompt,
            selling_points=selling_points,
            reference_hint="上传产品侧面/背面图",
            alt_text=f"{title_ru or product_name} — вид сбоку",
        ))

        # 副图2：尺寸/细节
        gallery2_prompt = self._gallery_prompt(scenario_key, product_name, "детали и размер", selling_points)
        slots.append(SlotVisualStrategy(
            slot="gallery2", title="副图-尺寸细节",
            scenario=scenario_key, prompt=gallery2_prompt,
            selling_points=[],
            reference_hint="上传产品带尺寸标注的图",
            alt_text=f"{title_ru or product_name} — размеры",
        ))

        # 副图3：场景使用
        if scenario_key != "minimalist_tech":
            gallery3_prompt = self._gallery_prompt(scenario_key, product_name, "использование в быту", selling_points)
            slots.append(SlotVisualStrategy(
                slot="gallery3", title="副图-使用场景",
                scenario=scenario_key, prompt=gallery3_prompt,
                selling_points=[],
                reference_hint="上传产品在使用中的照片",
                alt_text=f"{title_ru or product_name} — использование",
            ))

        return slots

    def _gallery_prompt(self, scenario_key: str, product_name: str, context: str, selling_points: List[str]) -> str:
        """生成副图 Prompt"""
        base = SCENARIOS[scenario_key]["prompt_template"]
        base = base.replace("[PRODUCT_NAME]", product_name)
        base = base.replace("[SELLING_POINT_1]", selling_points[0] if selling_points else "")
        base = base.replace("[SELLING_POINT_2]", selling_points[1] if len(selling_points) > 1 else "")
        base = base.replace("[INGREDIENTS]", "premium ingredients")
        base = base.replace("[COLOR]", "light gray")

        # 添加描述变更
        base += f"\n\nKey difference: This photo shows the product from {context} perspective."
        return base

    def _check_warnings(self, category: str, features: List[str], title_ru: str) -> List[str]:
        """生成警告"""
        warnings = []
        if not title_ru:
            warnings.append("俄文标题为空，生图后Alt文本将使用中文占位")
        if not features:
            warnings.append("无商品特性信息，卖点文案将使用默认值")
        if not any(f in category for f in ["猫", "狗", "宠物", "кошк", "собак", "зоо"]):
            warnings.append("品类可能不是宠物类，场景匹配可能不精确")
        return warnings

    def to_text(self, result: ImageStrategyResult) -> str:
        """将视觉策略输出为人类可读的文本（方便复制）"""
        lines = []
        lines.append("=" * 60)
        lines.append(f"商品: {result.product_name}")
        lines.append(f"品类: {result.category}")
        lines.append(f"匹配场景: {result.matched_scenario} — {result.scenario_description}")
        lines.append(f"生成时间: {result.generated_at}")
        lines.append("=" * 60)

        for slot in result.slots:
            lines.append(f"\n{'─' * 60}")
            lines.append(f"【{slot.title}】({'必填' if slot.required else '选配'})")
            lines.append(f"参考图建议: {slot.reference_hint}")

            if slot.selling_points:
                lines.append(f"俄语卖点: {' / '.join(slot.selling_points)}")

            lines.append(f"\nGemini Prompt (复制以下到 Gemini 2.5 Flash / Nano Banana):")
            lines.append(f"{'─' * 40}")
            lines.append(slot.prompt)
            lines.append(f"{'─' * 40}")
            lines.append(f"Alt文本: {slot.alt_text}")

            if slot.warnings:
                for w in slot.warnings:
                    lines.append(f"⚠ {w}")

        if result.global_warnings:
            lines.append(f"\n{'─' * 60}")
            lines.append("全局提示:")
            for w in result.global_warnings:
                lines.append(f"  ⚠ {w}")

        lines.append(f"\n{'=' * 60}")
        lines.append("使用方法:")
        lines.append("1. 上传抠好的产品白底图到 Gemini 2.5 Flash")
        lines.append("2. 选 Nano Banana Pro 模型")
        lines.append("3. 粘贴对应图位的 Prompt")
        lines.append("4. 确保输出比例 3:4，可后期裁剪")
        return "\n".join(lines)


# ══════════════════════════════════════════════════════════
# 兼容旧接口（图片校验 + Alt文本）
# ══════════════════════════════════════════════════════════

class ImageValidator:
    """图片合规校验（保留旧功能）"""

    @staticmethod
    def validate_url(url: str) -> List[str]:
        errors = []
        try:
            resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code != 200:
                return [f"HTTP {resp.status_code}"]
            img = Image.open(io.BytesIO(resp.content))
            w, h = img.size
            fmt = img.format or ""
            if w < 200 or h < 200:
                errors.append(f"分辨率过低 {w}×{h}")
            if w > 4320 or h > 7680:
                errors.append(f"分辨率过高 {w}×{h}")
            if fmt.upper() not in ["JPEG", "PNG", "WEBP"]:
                errors.append(f"格式不支持: {fmt}")
        except Exception as e:
            errors.append(str(e)[:60])
        return errors


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    gen = VisualStrategyGenerator()

    # 测试1: 猫抓板（应匹配温馨居家）
    print("=" * 60)
    print("测试: 猫抓板 瓦楞纸 可折叠")
    print("=" * 60)
    result = gen.generate(
        product_name="猫抓板 瓦楞纸 可折叠",
        category="猫抓板",
        features=["складной", "экологичный", "прочный"],
        title_ru="Когтеточка для кошек картонная складная",
        pet_type="cat",
    )
    print(gen.to_text(result))

    # 测试2: 自动饮水机（应匹配极简科技）
    print("\n\n")
    print("=" * 60)
    print("测试: 宠物自动饮水机 静音水泵")
    print("=" * 60)
    result2 = gen.generate(
        product_name="宠物自动饮水机 静音水泵",
        category="宠物用品",
        features=["тихий", "большой", "с фильтром"],
        title_ru="Автоматическая поилка для кошек тихая",
        pet_type="cat",
    )
    print(gen.to_text(result2))
