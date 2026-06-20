#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
连接到已有浏览器，访问代理节点面板获取订阅信息
用法：
    python browser_connect.py --url "https://cxb003.pages.dev/admin"
"""

import asyncio
import argparse
import json
import sys

sys.path.insert(0, '.')
from app.services.playwright_extractor import PlaywrightExtractor


async def main():
    parser = argparse.ArgumentParser(description='连接已有浏览器获取代理配置')
    parser.add_argument('--url', default='https://cxb003.pages.dev/admin', help='要访问的URL')
    parser.add_argument('--port', type=int, default=9222, help='Chrome CDP端口')
    parser.add_argument('--screenshot', default='proxy_panel.png', help='截图保存路径')
    args = parser.parse_args()

    print(f"连接到浏览器 CDP 端口 {args.port}...")

    extractor = PlaywrightExtractor(cdp_port=args.port)

    try:
        browser = await extractor._ensure_browser()
        print("已连接到浏览器")

        # 获取现有页面
        pages = await extractor.get_existing_pages()
        print(f"当前打开的页面数: {len(pages)}")

        # 使用第一个页面或创建新页面
        if pages:
            page = pages[0]
            print(f"使用现有页面: {page.url}")
        else:
            context = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = await context.new_page()

        # 导航到目标 URL
        print(f"导航到: {args.url}")
        await page.goto(args.url, wait_until='networkidle', timeout=30000)
        await asyncio.sleep(2)

        # 截图
        await page.screenshot(path=args.screenshot)
        print(f"截图保存到: {args.screenshot}")

        # 获取页面内容
        content = await page.content()
        print(f"页面长度: {len(content)} 字符")

        # 尝试获取页面文本
        text = await page.evaluate("() => document.body.innerText")
        print("\n=== 页面文本内容 ===")
        print(text[:2000] if text else "(无文本)")

        # 尝试查找订阅链接
        print("\n=== 查找订阅链接 ===")
        links = await page.evaluate("""
            () => {
                const results = [];
                // 查找所有链接
                document.querySelectorAll('a').forEach(a => {
                    const href = a.href || '';
                    if (href.includes('sub') || href.includes('subscribe') ||
                        href.includes('vmess') || href.includes('vless') ||
                        href.includes('trojan') || href.includes('ss://')) {
                        results.push({text: a.innerText, href: href});
                    }
                });
                // 查找所有 input
                document.querySelectorAll('input').forEach(input => {
                    const val = input.value || '';
                    if (val.includes('http') || val.includes('vmess') ||
                        val.includes('vless') || val.includes('trojan')) {
                        results.push({type: 'input', value: val});
                    }
                });
                return results;
            }
        """)
        if links:
            print("找到的链接:")
            print(json.dumps(links, ensure_ascii=False, indent=2))
        else:
            print("未找到明显的订阅链接，请查看截图")

        # 保持连接，不关闭浏览器
        print("\n完成。浏览器保持打开状态。")

    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    asyncio.run(main())
