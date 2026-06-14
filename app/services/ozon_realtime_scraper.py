# -*- coding: utf-8 -*-
"""
Ozon 实时竞品爬虫 (真实 Chrome 版)
=====================================
用用户真实 Chrome 浏览器抓取 Ozon 数据，
绕过 headless 检测。

原理:
  Playwright 的 headless Chromium 会被 Ozon WAF 识别。
  改用 subprocess 启动真实 Chrome → CDP 连接 → 抓取
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import time
import re
import logging
from typing import Dict, List, Optional
from datetime import datetime
from dataclasses import dataclass, field

logger = logging.getLogger("services.ozon_realtime_scraper")


@dataclass
class CompetitorProduct:
    product_id: str = ""
    title: str = ""
    price_rub: float = 0.0
    original_price_rub: float = 0.0
    rating: float = 0.0
    review_count: int = 0
    sales_estimate: int = 0
    image_url: str = ""
    product_url: str = ""
    seller_name: str = ""


@dataclass
class CompetitorAnalysis:
    keyword: str = ""
    keyword_cn: str = ""
    competitor_count: int = 0
    avg_price_rub: float = 0.0
    median_price_rub: float = 0.0
    min_price_rub: float = 0.0
    max_price_rub: float = 0.0
    avg_rating: float = 0.0
    avg_reviews: int = 0
    avg_sales: int = 0
    competition_level: str = "unknown"
    data_source: str = "realtime_chrome"
    competitors: List[CompetitorProduct] = field(default_factory=list)
    top_sellers: List[dict] = field(default_factory=list)
    analyzed_at: str = ""
    data_quality_warnings: List[str] = field(default_factory=list)


class OzonRealtimeScraper:
    """
    用真实 Chrome 抓取 Ozon 竞品数据

    不需要任何 API Key，只需要 Chrome 浏览器。
    """

    CHROME_PATHS = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]

    CDP_PORT = 9227  # 与 Wordstat bridge 错开

    EXTRACT_JS = """
    () => {
        const products = [];
        const seen = new Set();

        // 策略1: data-widget 商品卡片
        let tiles = document.querySelectorAll('[data-widget="searchResultsV2"] a[href*="/product/"], [data-widget="searchResults"] a[href*="/product/"]');
        tiles = tiles.length > 0 ? tiles : document.querySelectorAll('a[href*="/product/"]');

        tiles.forEach(a => {
            const href = a.getAttribute('href') || '';
            const m = href.match(/-(\\d+)\\//);
            if (!m || seen.has(m[1])) return;
            seen.add(m[1]);

            const tile = a.closest('[class*="tile"]') || a.closest('[class*="card"]') || a;
            const text = tile.textContent || '';

            // 价格
            let price = 0;
            const priceMatch = text.match(/(\\d[\\d\\s]*)\\s*₽/);
            if (priceMatch) price = parseInt(priceMatch[1].replace(/\\s/g, ''));

            // 标题
            const titleEl = a.querySelector('span, div:not([class*=\"price\"])');
            const title = titleEl ? titleEl.textContent.trim().substring(0, 150) : '';

            // 评分
            let rating = 0, reviews = 0;
            const rtMatch = text.match(/(\\d[.,]\\d)\\s*([\\d\\s]*?)\\s*отзыв/);
            if (rtMatch) {
                rating = parseFloat(rtMatch[1].replace(',', '.'));
                reviews = parseInt((rtMatch[2] || '').replace(/\\s/g, '')) || 0;
            }

            // 图片
            const img = tile.querySelector('img');
            const imageUrl = img ? (img.src || img.getAttribute('data-src') || '') : '';

            // 卖家
            let seller = '';
            const sellerLink = tile.querySelector('a[href*="/seller/"]');
            if (sellerLink) seller = (sellerLink.textContent || '').trim().substring(0, 50);

            if (price > 0) {
                products.push({
                    id: m[1], title, price,
                    rating, reviews,
                    seller, image: imageUrl,
                    url: href.split('?')[0],
                });
            }
        });
        return { products, total: products.length };
    }
    """

    def __init__(self):
        pass

    def scrape(self, keyword: str, keyword_cn: str = "",
               max_products: int = 20) -> CompetitorAnalysis:
        """
        抓取 Ozon 竞品数据
        """
        result = CompetitorAnalysis(
            keyword=keyword, keyword_cn=keyword_cn,
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        browser = None
        import subprocess, shutil

        chrome_exe = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        if not os.path.exists(chrome_exe):
            chrome_exe = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"

        tmp_profile = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "chrome_tmp_ozon"
        )
        if os.path.exists(tmp_profile):
            try: shutil.rmtree(tmp_profile)
            except: pass

        chrome_proc = None
        try:
            from playwright.sync_api import sync_playwright

            # 1. subprocess 启动真实 Chrome（不被检测为 headless）
            chrome_proc = subprocess.Popen(
                [chrome_exe,
                 f"--remote-debugging-port={self.CDP_PORT}",
                 f"--user-data-dir={tmp_profile}",
                 "--no-first-run", "--no-default-browser-check"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(3)

            # 2. CDP 连接
            pw = sync_playwright().start()
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{self.CDP_PORT}")

            # 找已有页面或新建
            pages = browser.contexts[0].pages if browser.contexts else []
            page = pages[0] if pages else browser.new_page()

            search_url = f"https://www.ozon.ru/search/?text={keyword.replace(' ', '+')}"
            logger.info(f"搜索: {search_url}")

            try:
                page.goto(search_url, timeout=25000, wait_until='domcontentloaded')
            except:
                pass  # 超时正常，WAF 可能延迟

            time.sleep(5)

            # 滚动（触发懒加载）
            for _ in range(2):
                try:
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(1.5)
                except:
                    break

            time.sleep(1)

            # 停止页面导航（WAF 延迟跳转）
            try:
                page.evaluate("window.stop()")
                time.sleep(1)
            except:
                pass

            # 提取数据
            products_raw = []
            try:
                raw = page.evaluate(self.EXTRACT_JS)
                if isinstance(raw, dict):
                    products_raw = raw.get("products", [])
            except Exception as e:
                logger.warning(f"提取失败: {e}")

            logger.info(f"提取到 {len(products_raw)} 个商品")
            page.close()

            if not products_raw:
                return self._empty(keyword, keyword_cn, "未提取到商品")

            # 处理
            prices = []
            for p in products_raw[:max_products]:
                comp = CompetitorProduct(
                    product_id=str(p.get("id", "")),
                    title=p.get("title", ""),
                    price_rub=float(p.get("price", 0)),
                    image_url=p.get("image", ""),
                    product_url=p.get("url", ""),
                    seller_name=p.get("seller", ""),
                    rating=float(p.get("rating", 0)),
                    review_count=int(p.get("reviews", 0)),
                )
                if comp.price_rub > 0:
                    prices.append(comp.price_rub)
                # 销量估算 - 修正版：月销量 ≈ 总评论数 / 上架月数 / 评论率
                if comp.review_count > 0:
                    avg_monthly_reviews = comp.review_count / 12  # 假设上架12个月
                    comp.sales_estimate = int(avg_monthly_reviews / 0.03)
                result.competitors.append(comp)

                if len(result.top_sellers) < 5:
                    result.top_sellers.append({
                        "title": comp.title[:50], "price": comp.price_rub,
                        "rating": comp.rating, "reviews": comp.review_count,
                        "seller": comp.seller_name,
                    })

            # 统计
            result.competitor_count = len(result.competitors)
            if prices:
                result.min_price_rub = min(prices)
                result.max_price_rub = max(prices)
                result.avg_price_rub = sum(prices) / len(prices)
                result.median_price_rub = sorted(prices)[len(prices) // 2]
                result.competition_level = "low" if len(prices) < 15 else "medium" if len(prices) < 40 else "high"

            logger.info(f"竞品分析完成: {keyword}, {result.competitor_count}个, 均价{result.avg_price_rub:.0f}₽")
            return result

        except Exception as e:
            logger.error(f"爬取失败: {e}")
            return self._empty(keyword, keyword_cn, str(e))

        finally:
            try:
                if chrome_proc:
                    chrome_proc.kill()
                    chrome_proc.wait(timeout=3)
            except:
                pass
            try: pw.stop()
            except: pass

    def _empty(self, keyword: str, cn_name: str, reason: str = "") -> CompetitorAnalysis:
        logger.error(f"Ozon 竞品爬取失败 ({reason})")
        return CompetitorAnalysis(
            keyword=keyword, keyword_cn=cn_name,
            data_source="unavailable",
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            data_quality_warnings=[f"采集不可用: {reason}"],
        )
