# -*- coding: utf-8 -*-
"""
Ozon类目自动匹配器
根据商品名称自动匹配Ozon类目ID
"""

import logging
from typing import Dict, Optional

logger = logging.getLogger("category_matcher")


class OzonCategoryMatcher:
    """
    Ozon类目自动匹配器

    功能：
    1. 关键词匹配类目
    2. 调用Ozon API获取类目树
    3. 模糊匹配最佳类目

    参考：Ozon官方类目ID参考
    """

    # 宠物用品类目映射
    PET_CATEGORY_MAP = {
        # 猫用品
        "猫抓板": 17028910,
        "когтеточка": 17028910,
        "猫窝": 17028911,
        "домик": 17028911,
        "лежанка": 17028911,
        "猫床": 17028911,
        "宠物床": 17028911,
        # 喂食器具
        "宠物喂食器": 17028912,
        "自动喂食器": 17028912,
        "миска": 17028913,
        "宠物碗": 17028913,
        "饮水机": 17028914,
        "宠物饮水机": 17028914,
        # 出行用品
        "宠物包": 17028915,
        "переноска": 17028915,
        "猫包": 17028915,
        "宠物笼": 17028916,
        # 猫爬架
        "猫爬架": 17028917,
        # 玩具
        "宠物玩具": 17028918,
        "игрушка": 17028918,
        # 其他宠物
        "狗窝": 17028920,
        "собач": 17028920,
        "宠物用品": 17028919,
        "宠物": 17028919,
    }

    # 家居用品类目
    HOME_CATEGORY_MAP = {
        "收纳盒": 17029001,
        "органайзер": 17029001,
        "收纳": 17029001,
        "储物盒": 17029001,
        "厨房收纳": 17029002,
        "挂钩": 17029003,
        "крючок": 17029003,
    }

    # 电子产品类目
    ELECTRONIC_CATEGORY_MAP = {
        "充电器": 17030001,
        "зарядн": 17030001,
        "usb": 17030002,
        "数据线": 17030003,
        "кабель": 17030003,
        "手机壳": 17030004,
        "чехол": 17030004,
        "耳机": 17030005,
        "наушник": 17030005,
    }

    # 母婴用品类目
    KIDS_CATEGORY_MAP = {
        "儿童玩具": 17030010,
        "детск": 17030010,
        "玩具": 17030010,
        "儿童书包": 17030011,
        "рюкзак": 17030011,
        "儿童餐具": 17030012,
    }

    # 默认类目（通用宠物用品）
    DEFAULT_CATEGORY_ID = 17028910

    def __init__(self):
        self._category_tree = None

    async def get_category_id(
        self,
        product_name: str,
        ozon_client=None,
        category_ru: str = "",
    ) -> int:
        """
        获取商品对应的Ozon类目ID

        Args:
            product_name: 商品名称（支持中俄英）
            ozon_client: Ozon API客户端（用于获取类目树）
            category_ru: 俄语品类名

        Returns:
            Ozon类目ID
        """
        name_lower = product_name.lower()

        # 1. 关键词精确匹配
        for keyword, cat_id in self._get_all_keywords().items():
            if keyword in name_lower:
                logger.info(f"[类目匹配] 关键词'{keyword}'匹配到类目{cat_id}")
                return cat_id

        # 2. 俄语品类匹配
        if category_ru:
            category_lower = category_ru.lower()
            for keyword, cat_id in self._get_all_keywords().items():
                if keyword in category_lower:
                    return cat_id

        # 3. 调用Ozon API模糊匹配
        if ozon_client:
            try:
                cat_id = await self._fuzzy_match_ozon(product_name, ozon_client)
                if cat_id:
                    return cat_id
            except Exception as e:
                logger.warning(f"[类目匹配] Ozon API匹配失败: {e}")

        # 4. 返回默认类目
        logger.warning(f"[类目匹配] 未找到匹配类目，使用默认类目{self.DEFAULT_CATEGORY_ID}")
        return self.DEFAULT_CATEGORY_ID

    def _get_all_keywords(self) -> Dict[str, int]:
        """合并所有类目关键词"""
        all_keywords = {}
        all_keywords.update(self.PET_CATEGORY_MAP)
        all_keywords.update(self.HOME_CATEGORY_MAP)
        all_keywords.update(self.ELECTRONIC_CATEGORY_MAP)
        all_keywords.update(self.KIDS_CATEGORY_MAP)
        return all_keywords

    async def _fuzzy_match_ozon(self, product_name: str, ozon_client) -> Optional[int]:
        """通过Ozon API进行模糊匹配"""
        try:
            # 获取类目树
            if self._category_tree is None:
                tree_result = await ozon_client.get_category_tree()
                if tree_result and "result" in tree_result:
                    self._category_tree = tree_result["result"]
                else:
                    return None

            # 简单匹配逻辑：搜索类目名称
            name_lower = product_name.lower()
            for cat in self._category_tree:
                cat_name = cat.get("title", "").lower()
                # 检查商品名称中的词是否在类目名称中
                for word in name_lower.split():
                    if len(word) > 3 and word in cat_name:
                        return cat.get("category_id")

        except Exception as e:
            logger.warning(f"[类目匹配] 模糊匹配失败: {e}")

        return None

    def get_category_name(self, category_id: int) -> str:
        """获取类目名称"""
        # 反向查找
        all_keywords = self._get_all_keywords()
        for keyword, cat_id in all_keywords.items():
            if cat_id == category_id:
                return keyword

        return f"类目{category_id}"

    def get_pet_categories(self) -> list:
        """获取宠物用品类目列表"""
        return [
            {"id": 17028910, "name": "猫抓板", "ru": "когтеточка"},
            {"id": 17028911, "name": "宠物窝/床", "ru": "лежанка"},
            {"id": 17028912, "name": "宠物喂食器", "ru": "кормушка"},
            {"id": 17028913, "name": "宠物碗", "ru": "миска"},
            {"id": 17028914, "name": "宠物饮水机", "ru": "поилка"},
            {"id": 17028915, "name": "宠物包/航空箱", "ru": "переноска"},
            {"id": 17028916, "name": "宠物笼", "ru": "клетка"},
            {"id": 17028917, "name": "猫爬架", "ru": "комплекс"},
            {"id": 17028918, "name": "宠物玩具", "ru": "игрушка"},
            {"id": 17028919, "name": "其他宠物用品", "ru": "товары для животных"},
        ]


# 全局实例
ozon_category_matcher = OzonCategoryMatcher()


def test_matcher():
    """测试类目匹配器"""
    print("=" * 60)
    print("Ozon类目自动匹配器测试")
    print("=" * 60)

    matcher = OzonCategoryMatcher()

    # 测试商品
    test_products = [
        "猫抓板 瓦楞纸 大号",
        "智能宠物喂食器",
        "宠物饮水机 自动",
        "猫窝 四季通用",
        "宠物玩具 逗猫棒",
        "USB充电线",
        "收纳盒 塑料",
        "儿童书包 小学生",
    ]

    print("\n类目匹配结果:")
    print("-" * 60)

    for name in test_products:
        cat_id = matcher.get_category_id(name)
        cat_name = matcher.get_category_name(cat_id)
        print(f"{name:20s} → 类目ID: {cat_id} ({cat_name})")


if __name__ == "__main__":
    test_matcher()