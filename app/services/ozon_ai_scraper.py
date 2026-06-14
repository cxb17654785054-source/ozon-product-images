"""
Ozon AI 爬虫服务 - 通过 CDP 操作本地 Chrome
"""
import json, logging, asyncio, httpx, websockets, urllib.parse

logger = logging.getLogger("ozon_ai_scraper")
CDP_URL = "http://localhost:9222"

# 改进的提取脚本 - 使用正确的 Ozon 选择器
CDP_EXTRACT = """
(() => {
    const results = [];
    const seen = new Set();

    // 使用 tile-root 选择器（Ozon 商品卡片）
    const tiles = document.querySelectorAll('.tile-root');

    tiles.forEach(tile => {
        // 找到商品链接
        const a = tile.querySelector('a[href*="/product/"]');
        if (!a) return;

        const href = a.href || a.getAttribute('href') || '';
        const m = href.match(/-(\\d+)\\//);
        if (!m || seen.has(m[1])) return;
        seen.add(m[1]);

        const text = tile.textContent || '';

        // 价格提取 - 当前价格（第一个 ₽ 符号前的数字）
        let price = 0;
        const priceMatch = text.match(/(\\d[\\d\\s\\u2009]*)\\s*₽/);
        if (priceMatch) {
            price = parseInt(priceMatch[1].replace(/[\\s\\u2009]/g, ''));
        }

        // 标题提取 - 在 "осталось" 后面，评分数字之前
        let title = '';
        const remainMatch = text.match(/осталось\\s*(.+?)\\s*\\d+[.,]\\d/);
        if (remainMatch) {
            title = remainMatch[1].trim();
        } else {
            // 备选: 找折扣百分比后面到评分之前
            const pctMatch = text.match(/-\\d+%\\s*(.+?)\\s*\\d+[.,]\\d/);
            if (pctMatch) {
                title = pctMatch[1].trim();
            }
        }

        title = title.replace(/\\s+/g, ' ').trim().substring(0, 100);

        // 跳过标题太短或无效的
        if (!title || title.length < 10) return;

        // 评分和评论数提取 - 改进版，避免误匹配价格
        let rating = 0;
        let reviews = 0;

        // 方法1: 找评分后跟评论数的模式
        const ratingPatterns = [
            /(\\d)[.,](\\d{1,2})\\s+(\\d{1,4})\\s*отзыв/,
        ];

        for (const pattern of ratingPatterns) {
            const match = text.match(pattern);
            if (match) {
                const r = parseFloat(match[1] + '.' + match[2]);
                if (r >= 0 && r <= 5) {
                    const rev = parseInt(match[3]);
                    if (rev < 10000) {
                        rating = r;
                        reviews = rev;
                        break;
                    }
                }
            }
        }

        // 方法2: 单独找评分（如果上面没找到）
        if (rating === 0) {
            const starMatch = text.match(/(\\d)[.,](\\d{1,2})\\s*отзыв/);
            if (starMatch) {
                const r = parseFloat(starMatch[1] + '.' + starMatch[2]);
                if (r >= 0 && r <= 5) {
                    rating = r;
                }
            }
        }

        // 单独提取评论数（如果上面没找到）
        if (reviews === 0) {
            const revMatch = text.match(/(\\d{1,4})\\s*(?:отзыв|отзыва|отзывов)/);
            if (revMatch) {
                const rev = parseInt(revMatch[1]);
                if (rev < 10000) reviews = rev;
            }
        }

        results.push({
            product_id: m[1],
            title: title,
            price_rub: price,
            rating: rating,
            review_count: reviews,
            product_url: href.startsWith('http') ? href : 'https://www.ozon.ru' + href
        });
    });

    return results;
})()
"""


async def _ensure_russian_keyword(keyword: str) -> str:
    if not keyword: return keyword
    cyrillic_count = sum(1 for c in keyword if 'Ѐ' <= c <= 'ӿ')
    total_alpha = sum(1 for c in keyword if c.isalpha())
    if total_alpha > 0 and cyrillic_count / total_alpha < 0.3:
        try:
            from app.services.minimax_client import minimax_client
            if minimax_client.api_key:
                resp = await minimax_client.chat_completion(
                    messages=[
                        {"role": "system", "content": "Translate to Russian Ozon search keyword. Return ONLY translation."},
                        {"role": "user", "content": f"Russian search keyword: {keyword}"},
                    ],
                    temperature=0.1, max_tokens=200,
                )
                if resp:
                    tr = resp.strip().strip('"\' ')
                    if tr:
                        logger.info(f"翻译: {keyword[:20]} -> {tr[:30]}")
                        return tr
        except Exception as e:
            logger.warning(f"翻译失败: {e}")
    return keyword


async def _cdp_send(ws, method, params=None):
    if not hasattr(_cdp_send, 'c'): _cdp_send.c = 1
    mid = _cdp_send.c; _cdp_send.c += 1
    await ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        raw = await ws.recv()
        r = json.loads(raw)
        if r.get("id") == mid: return r


async def _wait_page_ready(ws, timeout=30):
    """等待页面加载完成（SPA 导航也等）"""
    for _ in range(timeout):
        r = await _cdp_send(ws, "Runtime.evaluate", {
            "expression": "document.readyState",
            "returnByValue": True,
        })
        state = r.get("result", {}).get("result", {}).get("value", "")
        if state == "complete":
            # 额外检查页面内容
            r2 = await _cdp_send(ws, "Runtime.evaluate", {
                "expression": "document.querySelector('body') ? document.body.innerHTML.length > 1000 : false",
                "returnByValue": True,
            })
            loaded = r2.get("result", {}).get("result", {}).get("value", False)
            if loaded:
                return True
        await asyncio.sleep(1)
    return False


async def search_ozon_competitors(keyword_ru: str, max_products: int = 50, **kwargs) -> dict:
    original_keyword = keyword_ru
    keyword_ru = await _ensure_russian_keyword(keyword_ru)
    translation_applied = keyword_ru != original_keyword
    encoded = urllib.parse.quote(keyword_ru)
    search_url = f"https://www.ozon.ru/search/?text={encoded}&from_global=true"
    logger.info(f"搜索: {keyword_ru[:30]}")

    result = {
        "success": False, "data_source": "unavailable",
        "competitors": [], "competitor_count": 0,
        "stats": {"min_price": 0, "max_price": 0, "avg_price": 0, "median_price": 0},
        "competition_level": "unknown", "error": None,
        "keyword_ru_used": keyword_ru,
        "translation_applied": translation_applied,
    }

    page_ws = None
    try:
        async with httpx.AsyncClient() as c:
            r = await c.put(f"{CDP_URL}/json/new", params={"url": "about:blank"}, timeout=5)
            page_ws = r.json().get("webSocketDebuggerUrl")
        if not page_ws:
            result["error"] = "Chrome连接失败"; return result

        async with websockets.connect(page_ws) as ws:
            await _cdp_send(ws, "Page.enable")
            await _cdp_send(ws, "Runtime.enable")
            await _cdp_send(ws, "Page.navigate", {"url": search_url})

            # 等待页面完全加载
            ready = await _wait_page_ready(ws)
            if not ready:
                logger.warning("页面加载超时")
            await asyncio.sleep(3)  # 等待 SPA 渲染

            # 智能滚动加载 - 动态检测加载完成
            prev_count = 0
            no_change_count = 0
            max_scrolls = 20  # 最大滚动次数
            min_wait = 1.0    # 最小等待时间
            max_wait = 3.0    # 最大等待时间
            current_wait = min_wait

            for i in range(max_scrolls):
                # 滚动到底部
                await _cdp_send(ws, "Runtime.evaluate", {
                    "expression": "window.scrollTo(0, document.body.scrollHeight)",
                })

                # 智能等待：检测 DOM 变化
                start_time = asyncio.get_event_loop().time()
                while asyncio.get_event_loop().time() - start_time < max_wait:
                    await asyncio.sleep(0.3)  # 短间隔检查

                    # 检查是否有新商品加载
                    count_ev = await _cdp_send(ws, "Runtime.evaluate", {
                        "expression": "document.querySelectorAll('.tile-root').length",
                        "returnByValue": True,
                    })
                    current_count = count_ev.get("result", {}).get("result", {}).get("value", 0)

                    # 如果商品数量增加，说明还在加载，继续等待
                    if current_count > prev_count:
                        prev_count = current_count
                        no_change_count = 0
                        # 有新内容时，缩短下次等待时间
                        current_wait = min_wait
                        break
                    else:
                        # 没有新内容，继续等待或进入下一次滚动
                        await asyncio.sleep(current_wait)
                        current_count_ev = await _cdp_send(ws, "Runtime.evaluate", {
                            "expression": "document.querySelectorAll('.tile-root').length",
                            "returnByValue": True,
                        })
                        new_count = current_count_ev.get("result", {}).get("result", {}).get("value", 0)
                        if new_count == current_count:
                            no_change_count += 1
                            break
                        else:
                            prev_count = new_count
                            no_change_count = 0
                            break

                # 连续2次没有新内容，认为加载完成
                if no_change_count >= 2:
                    logger.info(f"智能检测: 滚动完成，共 {prev_count} 个商品，用时 {i+1} 次滚动")
                    break

                # 如果已经有足够多的商品，提前结束
                if prev_count >= max_products:
                    logger.info(f"商品数量已达标: {prev_count} >= {max_products}")
                    break

            # 等待最后一批内容渲染
            await asyncio.sleep(1)

            # 提取数据
            ev = await _cdp_send(ws, "Runtime.evaluate", {
                "expression": CDP_EXTRACT, "returnByValue": True, "awaitPromise": True,
            })
            competitors = ev.get("result", {}).get("result", {}).get("value") or []

        if competitors:
            valid = [c for c in competitors if c.get("title") and len(c["title"]) > 5]
            result["success"] = True
            result["data_source"] = "playwright_cdp"
            result["competitors"] = valid[:max_products]
            result["competitor_count"] = len(valid)
            result["stats"] = _compute_stats(valid)
            result["competition_level"] = _compute_level(len(valid))
            prices_with_price = sum(1 for c in valid if c.get("price_rub", 0) > 0)
            ratings_with_rating = sum(1 for c in valid if c.get("rating", 0) > 0)
            logger.info(f"OK: {len(valid)}个竞品, {prices_with_price}个有价格, {ratings_with_rating}个有评分")
        else:
            result["error"] = "未找到竞品"

    except Exception as e:
        logger.error(f"异常: {e}", exc_info=True)
        result["error"] = str(e)
    finally:
        if page_ws:
            try:
                tid = page_ws.rstrip("/").split("/")[-1]
                async with httpx.AsyncClient() as c:
                    await c.put(f"{CDP_URL}/json/close/{tid}", timeout=3)
            except: pass
    return result


def _compute_stats(competitors):
    prices = [c.get("price_rub", 0) for c in competitors if c.get("price_rub", 0) > 0]
    if not prices: return {"min_price": 0, "max_price": 0, "avg_price": 0, "median_price": 0}
    prices.sort()
    n = len(prices)
    return {
        "min_price": min(prices), "max_price": max(prices),
        "avg_price": round(sum(prices) / n, 1),
        "median_price": prices[n // 2] if n % 2 else (prices[n // 2 - 1] + prices[n // 2]) / 2,
    }


def _compute_level(count):
    if count < 10: return "very_low"
    if count < 30: return "low"
    if count < 60: return "medium"
    if count < 120: return "high"
    return "very_high"
