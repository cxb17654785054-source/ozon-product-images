# -*- coding: utf-8 -*-
"""
竞品分析模块
从 ozon_competitor_prices.json 加载真实竞品数据
用于蓝海分析和定价参考
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass


@dataclass
class CompetitorData:
    """竞品数据结构"""
    product_id: str
    title: str
    price_rub: float
    all_prices: List[float]
    url: str
    
    @property
    def price_range(self) -> Tuple[float, float]:
        """价格区间 [最低, 最高]"""
        if self.all_prices:
            return (min(self.all_prices), max(self.all_prices))
        return (self.price_rub, self.price_rub)
    
    @property
    def median_price(self) -> float:
        """中位价格"""
        if self.all_prices:
            sorted_prices = sorted(self.all_prices)
            n = len(sorted_prices)
            if n % 2 == 0:
                return (sorted_prices[n//2-1] + sorted_prices[n//2]) / 2
            return sorted_prices[n//2]
        return self.price_rub


class CompetitorAnalyzer:
    """
    竞品分析器
    
    从 ozon_competitor_prices.json 加载数据，提供：
    - 品类竞品列表
    - 价格分布
    - 蓝海判断依据
    """
    
    def __init__(self, data_file: str = None):
        # 默认数据文件路径
        if data_file is None:
            data_file = Path(__file__).parent.parent / "ozon_competitor_prices.json"
        
        self.data_file = Path(data_file)
        self.data = self._load_data()
        
        # 俄文关键词映射
        self.category_keywords = {
            'когтеточка': 'cat_scratcher',
            'лежанка': 'pet_bed',
            'миска': 'pet_bowl',
            'домик': 'pet_house',
            'переноска': 'pet_carrier',
            'игрушка': 'pet_toy',
            'зарядное': 'usb_charger',
            'usb': 'usb_device',
        }
    
    def _load_data(self) -> dict:
        """加载竞品数据"""
        try:
            if self.data_file.exists():
                with open(self.data_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            return {}
        except Exception as e:
            print(f"加载竞品数据失败: {e}")
            return {}
    
    def get_competitors(self, keyword: str) -> List[dict]:
        """获取某品类的竞品列表"""
        # 找到匹配的品类
        matched_category = None
        for ru_key, cat in self.category_keywords.items():
            if ru_key in keyword.lower():
                matched_category = ru_key
                break
        
        if matched_category and matched_category in self.data:
            return self.data[matched_category].get('items', [])
        
        # 尝试模糊匹配
        for cat_key, cat_data in self.data.items():
            if cat_key in keyword.lower() or keyword.lower() in cat_key:
                return cat_data.get('items', [])
        
        return []
    
    def analyze_category(self, keyword: str) -> Dict:
        """
        分析某品类市场
        
        Returns:
            {
                'competitor_count': int,
                'avg_price': float,
                'median_price': float,
                'price_range': (min, max),
                'low_price_count': int,      # 低价竞品数量
                'high_price_count': int,     # 高价竞品数量
                'market_heat': str,           # 市场热度
                'recommendation': str,
            }
        """
        competitors = self.get_competitors(keyword)
        
        if not competitors:
            return {
                'competitor_count': 0,
                'avg_price': 0,
                'median_price': 0,
                'price_range': (0, 0),
                'low_price_count': 0,
                'high_price_count': 0,
                'market_heat': 'unknown',
                'recommendation': '无竞品数据，需手动调研',
            }
        
        # 统计价格
        prices = [c.get('price_rub', 0) for c in competitors]
        all_prices_flat = []
        for c in competitors:
            all_prices_flat.extend(c.get('all_prices', [c.get('price_rub', 0)]))
        
        # 计算指标
        avg_price = sum(prices) / len(prices) if prices else 0
        median_price = sorted(prices)[len(prices)//2] if prices else 0
        min_price = min(prices) if prices else 0
        max_price = max(prices) if prices else 0
        
        # 低价/高价分类
        low_threshold = median_price * 0.7
        high_threshold = median_price * 1.3
        low_count = len([p for p in prices if p < low_threshold])
        high_count = len([p for p in prices if p > high_threshold])
        
        # 市场热度判断
        if len(competitors) > 50:
            market_heat = "hot"
        elif len(competitors) > 20:
            market_heat = "medium"
        else:
            market_heat = "cold"
        
        # 蓝海判断：竞品少+价格空间大=蓝海
        price_space_score = (max_price - min_price) / median_price if median_price > 0 else 0
        
        if len(competitors) < 20 and price_space_score > 0.5:
            blue_ocean = True
        elif len(competitors) < 10:
            blue_ocean = True
        else:
            blue_ocean = False
        
        recommendation = "蓝海机会" if blue_ocean else "红海市场，需差异化"
        
        return {
            'competitor_count': len(competitors),
            'avg_price': round(avg_price, 0),
            'median_price': round(median_price, 0),
            'price_range': (round(min_price, 0), round(max_price, 0)),
            'low_price_count': low_count,
            'high_price_count': high_count,
            'market_heat': market_heat,
            'blue_ocean': blue_ocean,
            'price_space_score': round(price_space_score, 2),
            'recommendation': recommendation,
        }
    
    def get_price_reference(self, product_price: float, keyword: str) -> Dict:
        """
        ��取定价参考
        
        基于竞品数据，给出：
        - 是否有价格优势
        - 推荐定价区间
        """
        competitors = self.get_competitors(keyword)
        
        if not competitors:
            return {
                'has_advantage': False,
                'recommended_price': product_price,
                'price_tier': 'unknown',
                'reason': '无竞品数据',
            }
        
        # 计算中位价
        prices = [c.get('price_rub', 0) for c in competitors]
        median = sorted(prices)[len(prices)//2]
        
        # 判断价格层级
        if product_price < median * 0.7:
            tier = "low"  # 低价竞争
        elif product_price > median * 1.3:
            tier = "high"  # 高价定位
        else:
            tier = "mid"   # 中等价位
        
        # 推荐价格：略低于中位价抢量，或略高于中位价做精品
        recommended = round(median * 0.95, -1)  # 中位价的95%，取整
        
        has_advantage = product_price < median
        
        return {
            'has_advantage': has_advantage,
            'median_price': median,
            'recommended_price': recommended,
            'price_tier': tier,
            'reason': f"竞品中位价{median}₽",
        }
    
    def get_market_summary(self) -> List[Dict]:
        """获取所有品类市场汇总"""
        summary = []
        
        for cat_key, cat_data in self.data.items():
            cn_name = cat_data.get('cn_name', cat_key)
            items = cat_data.get('items', [])
            
            if items:
                prices = [item.get('price_rub', 0) for item in items]
                avg_price = sum(prices) / len(prices)
                
                summary.append({
                    'category': cat_key,
                    'cn_name': cn_name,
                    'competitor_count': len(items),
                    'avg_price': round(avg_price, 0),
                    'min_price': min(prices),
                    'max_price': max(prices),
                })
        
        # 按竞品数量排序
        summary.sort(key=lambda x: x['competitor_count'])
        return summary


# ============ 主函数 ============
def get_competitor_data(keyword: str) -> Optional[Dict]:
    """
    获取品类竞品数据
    
    Args:
        keyword: 商品关键词 (俄语)
    
    Returns:
        市场分析dict 或 None
    """
    try:
        analyzer = CompetitorAnalyzer()
        return analyzer.analyze_category(keyword)
    except Exception as e:
        return None


if __name__ == '__main__':
    # 测试
    analyzer = CompetitorAnalyzer()
    
    print("=" * 60)
    print("竞品数据分析")
    print("=" * 60)
    
    # 打印市场汇总
    summary = analyzer.get_market_summary()
    print("\n品类市场汇总:")
    for s in summary[:5]:
        print(f"  {s['cn_name']}: {s['competitor_count']}个竞品, "
              f"均价{s['avg_price']}₽, 区间{s['min_price']}-{s['max_price']}₽")
    
    # 测试单个品类
    print("\n\n测试: когтеточка (猫抓板)")
    result = analyzer.analyze_category("когтеточка для кошек")
    print(f"  竞品数: {result['competitor_count']}")
    print(f"  中位价: {result['median_price']}₽")
    print(f"  价格区间: {result['price_range']}₽")
    print(f"  市场热度: {result['market_heat']}")
    print(f"  建议: {result['recommendation']}")