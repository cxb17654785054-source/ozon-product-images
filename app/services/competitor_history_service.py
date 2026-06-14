# -*- coding: utf-8 -*-
"""
竞品历史存储服务

存储竞品分析历史，支持趋势分析
"""
import logging
from datetime import UTC, datetime, timedelta
from typing import List, Optional, Dict
from pathlib import Path

from app.models.competitor import CompetitorAnalysis, CompetitorProduct

logger = logging.getLogger("services.competitor_history")


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class CompetitorHistoryService:
    """
    竞品历史存储服务

    使用SQLite存储（轻量级，无需额外依赖）
    """

    def __init__(self, db_path: str = None):
        if db_path is None:
            db_path = Path(__file__).parent.parent.parent / "data" / "competitor_history.db"
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self):
        """初始化数据库"""
        import sqlite3

        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(str(self.db_path))
        cur = conn.cursor()

        # 竞品分析历史表
        cur.execute("""
            CREATE TABLE IF NOT EXISTS competitor_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                keyword_cn TEXT DEFAULT '',
                analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                data_source TEXT DEFAULT 'unknown',
                competitor_count INTEGER DEFAULT 0,
                competition_level TEXT DEFAULT 'unknown',
                min_price_rub REAL DEFAULT 0,
                max_price_rub REAL DEFAULT 0,
                avg_price_rub REAL DEFAULT 0,
                median_price_rub REAL DEFAULT 0,
                price_std REAL DEFAULT 0,
                avg_rating REAL DEFAULT 0,
                avg_reviews INTEGER DEFAULT 0,
                avg_monthly_sales INTEGER DEFAULT 0,
                top3_sales_share REAL DEFAULT 0,
                fbp_share REAL DEFAULT 0,
                blue_ocean_score REAL DEFAULT 0,
                search_volume INTEGER DEFAULT 0,
                recommendation TEXT DEFAULT '',
                top_sellers_json TEXT DEFAULT '[]',
                warnings_json TEXT DEFAULT '[]'
            )
        """)

        # 竞品价格历史表
        cur.execute("""
            CREATE TABLE IF NOT EXISTS competitor_price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT NOT NULL,
                title TEXT DEFAULT '',
                seller_name TEXT DEFAULT '',
                price_rub REAL NOT NULL,
                original_price_rub REAL DEFAULT 0,
                recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                keyword TEXT
            )
        """)

        # 创建索引
        cur.execute("CREATE INDEX IF NOT EXISTS idx_keyword ON competitor_history(keyword)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_analyzed_at ON competitor_history(analyzed_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_product_id ON competitor_price_history(product_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_recorded_at ON competitor_price_history(recorded_at)")

        conn.commit()
        conn.close()

        logger.info(f"竞品历史数据库初始化完成: {self.db_path}")

    def save_analysis(self, analysis: CompetitorAnalysis) -> int:
        """
        保存竞品分析结果

        Returns:
            记录ID
        """
        import sqlite3
        import json

        conn = sqlite3.connect(str(self.db_path))
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO competitor_history (
                keyword, keyword_cn, analyzed_at, data_source,
                competitor_count, competition_level,
                min_price_rub, max_price_rub, avg_price_rub, median_price_rub, price_std,
                avg_rating, avg_reviews, avg_monthly_sales,
                top3_sales_share, fbp_share,
                blue_ocean_score, search_volume,
                recommendation, top_sellers_json, warnings_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            analysis.keyword,
            analysis.keyword_cn,
            analysis.collected_at.isoformat() if analysis.collected_at else _utcnow_naive().isoformat(),
            analysis.data_source.value if hasattr(analysis.data_source, 'value') else str(analysis.data_source),
            analysis.competitor_count,
            analysis.competition_level.value if hasattr(analysis.competition_level, 'value') else str(analysis.competition_level),
            analysis.min_price_rub,
            analysis.max_price_rub,
            analysis.avg_price_rub,
            analysis.median_price_rub,
            analysis.price_std,
            analysis.avg_rating,
            analysis.avg_reviews,
            analysis.avg_monthly_sales,
            analysis.top3_sales_share,
            analysis.fbp_share,
            analysis.blue_ocean_score,
            0,  # search_volume 需要单独存储
            analysis.recommendation,
            json.dumps(analysis.top_sellers, ensure_ascii=False),
            json.dumps(analysis.data_quality_warnings, ensure_ascii=False),
        ))

        record_id = cur.lastrowid

        # 保存竞品价格历史
        for comp in analysis.competitors:
            cur.execute("""
                INSERT INTO competitor_price_history (
                    product_id, title, seller_name, price_rub, original_price_rub, keyword
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                comp.product_id,
                comp.title[:200],
                comp.seller_name[:100],
                comp.price_rub,
                comp.original_price_rub,
                analysis.keyword,
            ))

        conn.commit()
        conn.close()

        logger.info(f"竞品分析已保存: keyword={analysis.keyword}, id={record_id}")
        return record_id

    def get_history(self, keyword: str, days: int = 30) -> List[Dict]:
        """
        获取关键词的历史分析记录

        Args:
            keyword: 关键词
            days: 查询天数

        Returns:
            历史记录列表
        """
        import sqlite3

        conn = sqlite3.connect(str(self.db_path))
        cur = conn.cursor()

        start_date = _utcnow_naive() - timedelta(days=days)

        cur.execute("""
            SELECT * FROM competitor_history
            WHERE keyword = ? AND analyzed_at >= ?
            ORDER BY analyzed_at DESC
        """, (keyword, start_date.isoformat()))

        columns = [desc[0] for desc in cur.description]
        rows = cur.fetchall()

        conn.close()

        return [dict(zip(columns, row)) for row in rows]

    def get_price_trend(self, product_id: str, days: int = 30) -> List[Dict]:
        """
        获取竞品价格趋势

        Args:
            product_id: 竞品ID
            days: 查询天数

        Returns:
            价格历史列表
        """
        import sqlite3

        conn = sqlite3.connect(str(self.db_path))
        cur = conn.cursor()

        start_date = _utcnow_naive() - timedelta(days=days)

        cur.execute("""
            SELECT product_id, title, price_rub, recorded_at
            FROM competitor_price_history
            WHERE product_id = ? AND recorded_at >= ?
            ORDER BY recorded_at ASC
        """, (product_id, start_date.isoformat()))

        columns = [desc[0] for desc in cur.description]
        rows = cur.fetchall()

        conn.close()

        return [dict(zip(columns, row)) for row in rows]

    def get_latest_analysis(self, keyword: str) -> Optional[Dict]:
        """
        获取最近一次分析结果
        """
        import sqlite3

        conn = sqlite3.connect(str(self.db_path))
        cur = conn.cursor()

        cur.execute("""
            SELECT * FROM competitor_history
            WHERE keyword = ?
            ORDER BY analyzed_at DESC
            LIMIT 1
        """, (keyword,))

        row = cur.fetchone()
        conn.close()

        if row:
            columns = [desc[0] for desc in cur.description]
            return dict(zip(columns, row))
        return None

    def analyze_trend(self, keyword: str, days: int = 30) -> Dict:
        """
        分析关键词趋势

        Returns:
            {
                'price_trend': 'rising'|'falling'|'stable',
                'competition_trend': 'increasing'|'decreasing'|'stable',
                'blue_ocean_trend': 'improving'|'declining'|'stable',
                'price_change_pct': float,
                'competition_change_pct': float,
            }
        """
        history = self.get_history(keyword, days)

        if len(history) < 2:
            return {
                'price_trend': 'stable',
                'competition_trend': 'stable',
                'blue_ocean_trend': 'stable',
                'price_change_pct': 0,
                'competition_change_pct': 0,
                'message': '数据不足，无法分析趋势',
            }

        # 按时间排序（旧->新）
        history.sort(key=lambda x: x['analyzed_at'])

        oldest = history[0]
        latest = history[-1]

        # 价格变化
        if oldest['avg_price_rub'] > 0 and latest['avg_price_rub'] > 0:
            price_change_pct = (latest['avg_price_rub'] - oldest['avg_price_rub']) / oldest['avg_price_rub'] * 100
            if price_change_pct > 5:
                price_trend = 'rising'
            elif price_change_pct < -5:
                price_trend = 'falling'
            else:
                price_trend = 'stable'
        else:
            price_change_pct = 0
            price_trend = 'stable'

        # 竞争度变化
        if oldest['competitor_count'] > 0 and latest['competitor_count'] > 0:
            competition_change_pct = (latest['competitor_count'] - oldest['competitor_count']) / oldest['competitor_count'] * 100
            if competition_change_pct > 20:
                competition_trend = 'increasing'
            elif competition_change_pct < -20:
                competition_trend = 'decreasing'
            else:
                competition_trend = 'stable'
        else:
            competition_change_pct = 0
            competition_trend = 'stable'

        # 蓝海评分变化
        if oldest['blue_ocean_score'] > 0 and latest['blue_ocean_score'] > 0:
            blue_ocean_change = latest['blue_ocean_score'] - oldest['blue_ocean_score']
            if blue_ocean_change > 10:
                blue_ocean_trend = 'improving'
            elif blue_ocean_change < -10:
                blue_ocean_trend = 'declining'
            else:
                blue_ocean_trend = 'stable'
        else:
            blue_ocean_trend = 'stable'

        return {
            'price_trend': price_trend,
            'competition_trend': competition_trend,
            'blue_ocean_trend': blue_ocean_trend,
            'price_change_pct': round(price_change_pct, 1),
            'competition_change_pct': round(competition_change_pct, 1),
            'oldest_date': oldest['analyzed_at'],
            'latest_date': latest['analyzed_at'],
            'data_points': len(history),
        }


# ============================================================
# 快速函数
# ============================================================

def save_competitor_analysis(analysis: CompetitorAnalysis) -> int:
    """保存竞品分析"""
    service = CompetitorHistoryService()
    return service.save_analysis(analysis)


def get_competitor_trend(keyword: str, days: int = 30) -> Dict:
    """获取竞品趋势"""
    service = CompetitorHistoryService()
    return service.analyze_trend(keyword, days)


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    from app.models.competitor import CompetitorProduct, CompetitionLevel, DataSource

    # 创建测试数据
    test_analysis = CompetitorAnalysis(
        keyword="когтеточка",
        keyword_cn="猫抓板",
        competitor_count=25,
        competition_level=CompetitionLevel.LOW,
        data_source=DataSource.PLAYWRIGHT_CDP,
        min_price_rub=500,
        max_price_rub=1500,
        avg_price_rub=850,
        median_price_rub=800,
        blue_ocean_score=65,
        recommendation="蓝海机会：竞品少、价格空间大",
        competitors=[
            CompetitorProduct(product_id="123", title="Test Product", price_rub=800),
        ],
    )

    # 保存
    service = CompetitorHistoryService()
    record_id = service.save_analysis(test_analysis)
    print(f"保存成功: id={record_id}")

    # 查询历史
    history = service.get_history("когтеточка", days=7)
    print(f"历史记录数: {len(history)}")

    # 分析趋势
    trend = service.analyze_trend("когтеточка", days=30)
    print(f"趋势分析: {trend}")
