# app/services/playwright_extractor.py
import asyncio, logging, json, re
from dataclasses import dataclass, field
from typing import List, Dict, Optional

from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)


@dataclass
class RawProductData:
    title_cn: str = ""
    offer_id: str = ""
    supplier: str = ""
    category_cn: str = ""
    main_sku_name: str = ""
    price_cny: float = 0.0
    weight_g: int = 500
    length_mm: int = 0
    width_mm: int = 0
    height_mm: int = 0
    freight_cny: float = 0.0
    images: List[str] = field(default_factory=list)
    sku_image: str = ""
    attributes_cn: Dict[str, str] = field(default_factory=dict)
    sku_props: List[dict] = field(default_factory=list)


class PlaywrightExtractor:
    def __init__(self, headless: bool = True, cdp_port: int = None):
        self.headless = headless
        self.cdp_port = cdp_port  # 连接到已有浏览器的 CDP 端口
        self._playwright = None
        self._browser = None

    async def _ensure_browser(self):
        if self._browser is None:
            self._playwright = await async_playwright().start()
            if self.cdp_port:
                # 连接到已有浏览器
                self._browser = await self._playwright.chromium.connect_over_cdp(
                    f"http://localhost:{self.cdp_port}"
                )
            else:
                # 启动新浏览器
                self._browser = await self._playwright.chromium.launch(
                    headless=self.headless,
                    args=['--disable-blink-features=AutomationControlled',
                          '--no-sandbox', '--disable-dev-shm-usage']
                )
        return self._browser

    async def extract(self, url_1688: str) -> RawProductData:
        browser = await self._ensure_browser()
        context = await browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36',
            locale='zh-CN'
        )
        page = await context.new_page()
        try:
            await page.goto(url_1688, wait_until='domcontentloaded', timeout=30000)

            # 检测反爬：x5sec captcha 或内嵌 punish 跳转
            page_title = await page.title()
            captcha_detected = await page.evaluate("""
                () => {
                    if (typeof window._config_ !== 'undefined' && window._config_.action === 'captcha') return true;
                    const bodyText = document.body ? document.body.innerText : '';
                    if (bodyText.includes('x5secdata') || bodyText.includes('punish')) return true;
                    return false;
                }
            """)
            if captcha_detected:
                logger.error(f"1688反爬验证页面(验证页面): {url_1688}")
                raise RuntimeError(
                    "1688反爬系统(x5sec)拦截了请求。需要: 1)国内代理IP 2)真实Chrome浏览器 3)有效的登录Cookie。"
                    f" 当前页面标题: {page_title}"
                )

            # 等待 __INIT_DATA 就绪
            await page.wait_for_function(
                "window.__INIT_DATA && window.__INIT_DATA.globalData && window.__INIT_DATA.globalData.skuModel",
                timeout=15000
            )
            # 额外等待确保图片等资源加载
            await asyncio.sleep(2)
            raw = await page.evaluate("() => { return window.__INIT_DATA; }")
            return self._parse_init_data(raw, url_1688)
        except Exception as e:
            logger.error(f"提取失败: {url_1688} - {e}")
            raise
        finally:
            await context.close()

    def _parse_init_data(self, init_data: dict, url: str) -> RawProductData:
        result = RawProductData()
        gd = init_data.get('globalData', {})
        sku_model = gd.get('skuModel', {})
        sku_info_map = sku_model.get('skuInfoMap', {})

        # 标题
        result.title_cn = (gd.get('title') or
            self._find_title_in_data(init_data) or '')
        if not result.title_cn:
            result.title_cn = gd.get('seoTitle', '')

        # offer_id
        result.offer_id = str(init_data.get('offerId', ''))
        if not result.offer_id:
            m = re.search(r'offer/(\d+)', url)
            if m: result.offer_id = m.group(1)

        # 主SKU（skuInfoMap 第一个 key）
        keys = list(sku_info_map.keys()) if sku_info_map else []
        if keys:
            first_key = keys[0]
            result.main_sku_name = first_key.replace(';', ' / ')
            first_detail = sku_info_map[first_key]
            # 价格：优先 discountPrice
            price_val = first_detail.get('discountPrice') or first_detail.get('salePrice') or first_detail.get('price', 0)
            try:
                result.price_cny = float(price_val)
            except (TypeError, ValueError):
                result.price_cny = 0.0
            # SKU图片
            result.sku_image = first_detail.get('img', '') or first_detail.get('image', '')

        # 供应商
        store_info = init_data.get('storeInfo', init_data.get('shopInfo', {}))
        result.supplier = store_info.get('name', store_info.get('companyName', ''))

        # 类目
        breadcrumbs = gd.get('breadcrumbs', gd.get('categoryPath', []))
        if breadcrumbs:
            result.category_cn = ' > '.join([b.get('name', '') for b in breadcrumbs if b.get('name')])

        # 重量：1688 productPageInfo.unitWeight can be packaging/box weight, not single-product weight.
        ppi = init_data.get('productDetailModule', {}).get('productPageInfo', {})
        weight_set = False
        if not weight_set:
            pws = ppi.get('pieceWeightScale', {}).get('pieceWeightScaleInfo', [])
            if pws and pws[0].get('weight'):
                try:
                    result.weight_g = int(float(pws[0]['weight']))
                except (ValueError, TypeError):
                    pass

        # 体积
        pack_info = ppi.get('packInfo', {})
        result.length_mm = int(pack_info.get('length', 0) or 0)
        result.width_mm = int(pack_info.get('width', 0) or 0)
        result.height_mm = int(pack_info.get('height', 0) or 0)

        # 运费
        pm = init_data.get('mainPrice', {}).get('fields', {}).get('finalPriceModel', {})
        twp = pm.get('tradeWithoutPromotion', {})
        freight_model = twp.get('freightModel', {})
        if freight_model.get('postageAmt'):
            try:
                result.freight_cny = float(freight_model['postageAmt'])
            except (ValueError, TypeError):
                pass

        # 图片
        images = gd.get('images', [])
        if not images:
            images = gd.get('imageList', [])
        result.images = [img if isinstance(img, str) else img.get('url', img.get('src', ''))
                        for img in images[:10] if img]

        # 属性
        result.sku_props = sku_model.get('skuProps', [])
        attrs = gd.get('attributes', gd.get('attrs', {}))
        if isinstance(attrs, dict):
            for k, v in attrs.items():
                if isinstance(v, dict):
                    result.attributes_cn[k] = v.get('value', v.get('name', str(v)))
                elif isinstance(v, str):
                    result.attributes_cn[k] = v

        return result

    def _find_title_in_data(self, data: dict) -> str:
        for key in ['title', 'subject', 'productName', 'offerTitle']:
            val = data.get(key, '')
            if val: return val
        # 递归查找
        for v in data.values():
            if isinstance(v, dict):
                t = self._find_title_in_data(v)
                if t: return t
        return ''

    async def close(self):
        if self.cdp_port:
            # 连接模式不关闭浏览器，只断开连接
            self._browser = None
        else:
            # 自己启动的浏览器才关闭
            if self._browser:
                await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    async def get_existing_contexts(self):
        """获取已有浏览器的所有上下文（用于连接模式）"""
        if not self.cdp_port or not self._browser:
            return []
        return self._browser.contexts

    async def get_existing_pages(self):
        """获取已有浏览器的所有页面（用于连接模式）"""
        contexts = await self.get_existing_contexts()
        pages = []
        for ctx in contexts:
            pages.extend(ctx.pages)
        return pages
