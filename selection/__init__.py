# 评分模块
from .scorer import ProductScorer, ProductScore

def quick_score(product, weights=None):
    """快速评分"""
    scorer = ProductScorer(weights)
    return scorer.score(product)

def batch_score(products, weights=None):
    """批量评分"""
    scorer = ProductScorer(weights)
    return [scorer.score(p) for p in products]

class ScoringResult:
    """评分结果"""
    pass
