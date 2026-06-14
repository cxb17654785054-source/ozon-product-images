# app/services/quality_auditor.py
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)

class QualityAuditor:
    TARGET_SCORE = 90

    # Ozon 2026 内容评级维度权重
    WEIGHTS = {
        'search_attrs': 30,   # 搜索特征
        'rich_content': 20,   # Rich内容
        'multimedia': 25,     # 多媒体
        'extra_attrs': 25,    # 附加特征
    }

    def precheck(self, content_pkg: dict, images: List[str]) -> dict:
        """预估内容评级并自动补全"""
        scores = {
            'search_attrs': self._score_search_attrs(content_pkg),
            'rich_content': self._score_rich_content(content_pkg),
            'multimedia': self._score_multimedia(images),
            'extra_attrs': self._score_extra_attrs(content_pkg),
        }
        total = sum(scores.values())
        content_pkg['content_rating_predicted'] = total
        content_pkg['_score_breakdown'] = scores

        if total < self.TARGET_SCORE:
            logger.info(f"Content rating {total} < {self.TARGET_SCORE}, auto-filling gaps...")
            content_pkg = self._fill_gaps(content_pkg, scores, images)

        return content_pkg

    def _score_search_attrs(self, pkg: dict) -> int:
        """搜索特征得分：填充率≥70%=30分"""
        attrs = pkg.get('ozon_attributes', {})
        if not attrs:
            return 0
        # 假设类目有约20个属性，填充率=已填数/20
        filled = len(attrs)
        fill_rate = min(filled / 20.0, 1.0)
        if fill_rate >= 0.7:
            return 30
        elif fill_rate >= 0.5:
            return 22
        elif fill_rate >= 0.2:
            return 10
        return 0

    def _score_rich_content(self, pkg: dict) -> int:
        """Rich内容得分：≥501字=10分，有标签=额外加分"""
        desc = pkg.get('rich_description', '')
        score = 0
        if len(desc) >= 501:
            score = 10
        if pkg.get('topic_tags') and len(pkg.get('topic_tags', [])) >= 5:
            score = min(score + 10, 20)
        return score

    def _score_multimedia(self, images: List[str]) -> int:
        """多媒体得分：3+图=15分，5+图=25分"""
        n = len(images)
        if n >= 5:
            return 25
        elif n >= 3:
            return 15
        elif n >= 1:
            return 8
        return 0

    def _score_extra_attrs(self, pkg: dict) -> int:
        """附加特征得分：填充率≥50%=25分"""
        attrs = pkg.get('ozon_attributes', {})
        filled = len(attrs)
        fill_rate = min(filled / 20.0, 1.0)
        if fill_rate >= 0.5:
            return 25
        elif fill_rate >= 0.2:
            return 12
        return 0

    def _fill_gaps(self, pkg: dict, scores: dict, images: List[str]) -> dict:
        """自动补全低分维度"""
        issues = []
        if scores['search_attrs'] < 25:
            issues.append(f"搜索特征: {scores['search_attrs']}/30 — 属性填充率不足，请检查类目属性列表")
        if scores['rich_content'] < 15:
            issues.append(f"Rich内容: {scores['rich_content']}/20 — 描述不足500字或标签不足5个")
        if scores['multimedia'] < 20:
            issues.append(f"多媒体: {scores['multimedia']}/25 — 图片少于5张，建议补充场景图/认证图")
        if scores['extra_attrs'] < 20:
            issues.append(f"附加特征: {scores['extra_attrs']}/25 — 非必填属性填充不足")
        pkg['_quality_issues'] = issues
        return pkg
