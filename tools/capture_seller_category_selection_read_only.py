"""Capture read-only Seller UI evidence for category/type selection."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright


INTERESTING_URL_TERMS = (
    "category",
    "type",
    "attribute",
    "description",
    "suggest",
    "classifier",
    "product",
    "item",
)


def _truncate(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    return value[:limit]


def _network_record_is_interesting(record: dict[str, Any]) -> bool:
    url = str(record.get("url") or "").lower()
    post_data = str(record.get("post_data") or "").lower()
    body_snippet = str(record.get("body_snippet") or "").lower()
    haystack = f"{url}\n{post_data}\n{body_snippet}"
    return any(term in haystack for term in INTERESTING_URL_TERMS)


def _network_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    interesting = [record for record in records if _network_record_is_interesting(record)]
    return {
        "total_record_count": len(records),
        "interesting_record_count": len(interesting),
        "status_counts": {
            str(status): sum(1 for record in records if record.get("status") == status)
            for status in sorted({record.get("status") for record in records if record.get("status") is not None})
        },
        "interesting_urls": [record.get("url") for record in interesting[-40:]],
    }


def _trim_records(records: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    return records[-limit:] if limit > 0 else []


async def _read_response(response: Any, body_snippet_chars: int) -> dict[str, Any]:
    request = response.request
    post_data = None
    try:
        post_data = request.post_data
    except Exception:  # pragma: no cover - live browser diagnostics only.
        post_data = None
    try:
        text = await response.text()
    except Exception as exc:  # pragma: no cover - live browser diagnostics only.
        return {
            "method": request.method,
            "url": response.url,
            "status": response.status,
            "post_data": _truncate(post_data, body_snippet_chars),
            "read_error": str(exc)[:300],
        }

    parsed = None
    try:
        parsed = json.loads(text)
    except Exception:
        pass
    return {
        "method": request.method,
        "url": response.url,
        "status": response.status,
        "post_data": _truncate(post_data, body_snippet_chars),
        "body_snippet": text[:body_snippet_chars],
        "json": parsed if isinstance(parsed, (dict, list)) else None,
    }


async def capture(args: argparse.Namespace) -> dict[str, Any]:
    run_dir = Path(args.run_dir)
    payload = json.loads((run_dir / "payload.json").read_text(encoding="utf-8"))
    request_records: list[dict[str, Any]] = []
    response_records: list[dict[str, Any]] = []

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(args.cdp_url)
        page = None
        for context in browser.contexts:
            for candidate_page in context.pages:
                if args.page_url_fragment in candidate_page.url:
                    page = candidate_page
                    break
            if page is not None:
                break
        if page is None:
            await browser.close()
            return {
                "success": False,
                "error": "seller_add_general_info_page_not_found",
                "safety_flags": _safety_flags(),
            }

        await page.bring_to_front()
        await page.wait_for_load_state("domcontentloaded")

        def on_request(request: Any) -> None:
            post_data = None
            try:
                post_data = request.post_data
            except Exception:  # pragma: no cover - live browser diagnostics only.
                post_data = None
            request_records.append(
                {
                    "method": request.method,
                    "url": request.url,
                    "post_data": _truncate(post_data, args.body_snippet_chars),
                }
            )

        async def on_response(response: Any) -> None:
            response_records.append(await _read_response(response, args.body_snippet_chars))

        page.on("request", on_request)
        page.on("response", lambda response: asyncio.create_task(on_response(response)))

        await page.evaluate("window.scrollTo(0, 0)")
        await _set_form_facts(page, payload, args)

        category_input = page.locator('input[name="descriptionCategoryId"]')
        await category_input.scroll_into_view_if_needed()
        before_click = await _page_state(page, 2500)
        box = await category_input.bounding_box()
        if box:
            await page.mouse.click(box["x"] + 30, box["y"] + box["height"] / 2)
        else:
            await category_input.click(force=True)

        await page.wait_for_timeout(args.after_click_wait_ms)
        after_click = await _page_state(page, 5000)
        screenshot_after = run_dir / "seller_category_selector_after_click.png"
        await page.screenshot(path=str(screenshot_after), full_page=False)

        if args.skip_search:
            search_attempt = {"attempted": False, "reason": "skip_search"}
        else:
            search_attempt = await _try_category_search(page, payload["name"])
            await page.wait_for_timeout(args.after_search_wait_ms)
        tree_click = None
        if args.click_pet_tree:
            tree_click = await _click_pet_tree(page, args)
            await page.wait_for_timeout(args.after_tree_click_wait_ms)
        final_state = await _page_state(page, 7000)
        screenshot_final = run_dir / "seller_category_selector_final.png"
        await page.screenshot(path=str(screenshot_final), full_page=False)
        await page.wait_for_timeout(1500)

        request_summary = _network_summary(request_records)
        response_summary = _network_summary(response_records)
        result = {
            "success": True,
            "source": "ozon_seller_ui_cdp_read_only",
            "page_url": page.url,
            "run_id": run_dir.name,
            "offer_id": payload.get("offer_id"),
            "product_name": payload.get("name"),
            "actions": [
                "filled_safe_product_facts",
                "opened_description_category_control",
                "captured_network_responses",
            ],
            "safety_flags": _safety_flags(),
            "before_click": before_click,
            "after_click": after_click,
            "search_attempt": search_attempt,
            "tree_click": tree_click,
            "final_state": final_state,
            "request_records": _trim_records(request_records, args.max_network_records),
            "request_record_count": len(request_records),
            "response_records": _trim_records(response_records, args.max_network_records),
            "response_record_count": len(response_records),
            "network_records": _trim_records(response_records, args.max_network_records),
            "network_record_count": len(response_records),
            "interesting_network_records": [
                record for record in _trim_records(response_records, args.max_network_records)
                if _network_record_is_interesting(record)
            ],
            "network_summary": {
                "requests": request_summary,
                "responses": response_summary,
            },
            "screenshots": [str(screenshot_after), str(screenshot_final)],
            "captured_at_epoch": time.time(),
        }
        output = run_dir / "seller_category_selection_evidence_read_only.json"
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        await browser.close()
        return {
            "success": True,
            "artifact": str(output),
            "request_record_count": len(request_records),
            "network_record_count": len(response_records),
            "interesting_network_record_count": response_summary["interesting_record_count"],
            "category_value": final_state.get("categoryValue"),
            "title_value": before_click.get("titleValue"),
            "body_preview": (final_state.get("bodyText") or "")[:1400],
            "search_attempt": search_attempt,
            "tree_click": tree_click,
        }


async def _fill_if_present(page: Any, name: str, value: str) -> None:
    locator = page.locator(f'input[name="{name}"]')
    if await locator.count():
        await locator.fill(value)


async def _set_form_facts(page: Any, payload: dict[str, Any], args: argparse.Namespace) -> None:
    facts = {
        "name": payload["name"],
        "offerId": payload["offer_id"],
        "depth": args.depth_mm,
        "width": args.width_mm,
        "height": args.height_mm,
        "weight": str(payload.get("weight") or args.weight_g),
    }
    await page.evaluate(
        """facts => {
            const setValue = (name, value) => {
                const el = document.querySelector(`input[name="${name}"]`);
                if (!el) return;
                const nextValue = String(value);
                if (el.value === nextValue) return;
                const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                setter.call(el, nextValue);
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
            };
            for (const [name, value] of Object.entries(facts)) setValue(name, value);
        }""",
        facts,
    )


async def _click_pet_tree(page: Any, args: argparse.Namespace) -> dict[str, Any]:
    await _clear_modal_search(page)
    if args.pet_tree_click_x is not None and args.pet_tree_click_y is not None:
        await page.mouse.click(args.pet_tree_click_x, args.pet_tree_click_y)
        return {
            "attempted": True,
            "clicked": True,
            "method": "fixed_coordinates",
            "x": args.pet_tree_click_x,
            "y": args.pet_tree_click_y,
        }
    for text in ("宠物用品", "Товары для животных"):
        locator = page.get_by_text(text, exact=True)
        if await locator.count():
            await locator.first.click()
            return {"attempted": True, "clicked": True, "text": text}
    coordinates = await page.evaluate(
        """() => {
            const match = [...document.querySelectorAll('body *')]
                .map(el => {
                    const r = el.getBoundingClientRect();
                    return {
                        text: (el.innerText || '').trim(),
                        x: r.x,
                        y: r.y,
                        w: r.width,
                        h: r.height,
                        visible: r.width > 0 && r.height > 0 && r.y > -100 && r.y < window.innerHeight
                    };
                })
                .filter(item => item.visible && item.text.includes('宠物用品'))
                .sort((a, b) => a.text.length - b.text.length)[0];
            return match || null;
        }"""
    )
    if coordinates:
        await page.mouse.click(coordinates["x"] + min(30, coordinates["w"] / 2), coordinates["y"] + coordinates["h"] / 2)
        return {"attempted": True, "clicked": True, "text": "宠物用品", "method": "coordinates", "coordinates": coordinates}
    return {"attempted": True, "clicked": False, "reason": "pet_category_text_not_found"}


async def _clear_modal_search(page: Any) -> None:
    await page.evaluate(
        """() => {
            const inputs = [...document.querySelectorAll('input')];
            const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
            for (const modalInput of inputs.filter(el => !el.getAttribute('name'))) {
                setter.call(modalInput, '');
                modalInput.dispatchEvent(new Event('input', { bubbles: true }));
                modalInput.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }"""
    )


async def _try_search_visible_input(page: Any, query: str) -> dict[str, Any]:
    inputs = await page.evaluate(
        """() => [...document.querySelectorAll('input')].map(el => {
            const r = el.getBoundingClientRect();
            return {
              name: el.getAttribute('name'),
              value: el.value,
              placeholder: el.getAttribute('placeholder'),
              x: r.x,
              y: r.y,
              w: r.width,
              h: r.height,
              visible: r.width > 0 && r.height > 0 && r.y < 900 && r.y > -100
            };
        }).filter(x => x.visible)"""
    )
    candidates = [
        item
        for item in inputs
        if item.get("name") not in {"name", "offerId", "depth", "width", "height", "weight", "price", "oldPrice"}
        and (item.get("placeholder") or item.get("name"))
    ]
    if not candidates:
        return {"attempted": False, "reason": "no_visible_search_input"}
    candidate = candidates[0]
    try:
        await page.mouse.click(candidate["x"] + 20, candidate["y"] + candidate["h"] / 2)
        await page.keyboard.type(query)
        return {"attempted": True, "candidate": candidate}
    except Exception as exc:  # pragma: no cover - live browser diagnostics only.
        return {"attempted": True, "candidate": candidate, "error": str(exc)[:300]}


async def _try_category_search(page: Any, query: str) -> dict[str, Any]:
    exact_placeholder = "类目名称、商品、类型或 Ozon 商品链接"
    search = page.get_by_placeholder(exact_placeholder)
    if await search.count():
        try:
            await search.click()
            await search.fill(query)
            return {"attempted": True, "method": "placeholder", "placeholder": exact_placeholder}
        except Exception as exc:  # pragma: no cover - live browser diagnostics only.
            return {
                "attempted": True,
                "method": "placeholder",
                "placeholder": exact_placeholder,
                "error": str(exc)[:300],
            }
    fallback = await _try_search_visible_input(page, query)
    fallback["method"] = "visible_input_fallback"
    return fallback


async def _page_state(page: Any, body_limit: int) -> dict[str, Any]:
    return await page.evaluate(
        """limit => ({
            url: location.href,
            scrollY: window.scrollY,
            titleValue: document.querySelector('input[name="name"]')?.value || '',
            categoryValue: document.querySelector('input[name="descriptionCategoryId"]')?.value || '',
            activeTag: document.activeElement?.tagName || null,
            activeName: document.activeElement?.getAttribute('name') || null,
            bodyText: document.body.innerText.slice(0, limit),
            buttons: [...document.querySelectorAll('button')].map(b => b.innerText).filter(Boolean).slice(0, 80),
            inputs: [...document.querySelectorAll('input')].map(el => ({
                name: el.getAttribute('name'),
                value: el.value,
                placeholder: el.getAttribute('placeholder')
            })).slice(0, 80)
        })""",
        body_limit,
    )


def _safety_flags() -> dict[str, bool]:
    return {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "clicked_finish_create": False,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdp-url", default="http://localhost:9333")
    parser.add_argument("--run-dir", default="data/listing_preflight/LP-7-20260603121221")
    parser.add_argument("--page-url-fragment", default="seller.ozon.ru/app/products/add/general-info")
    parser.add_argument("--depth-mm", default="140")
    parser.add_argument("--width-mm", default="60")
    parser.add_argument("--height-mm", default="60")
    parser.add_argument("--weight-g", default="42")
    parser.add_argument("--after-click-wait-ms", type=int, default=3500)
    parser.add_argument("--after-search-wait-ms", type=int, default=5000)
    parser.add_argument("--skip-search", action="store_true")
    parser.add_argument("--after-tree-click-wait-ms", type=int, default=3000)
    parser.add_argument("--max-network-records", type=int, default=300)
    parser.add_argument("--body-snippet-chars", type=int, default=4000)
    parser.add_argument("--click-pet-tree", action="store_true")
    parser.add_argument("--pet-tree-click-x", type=float, default=None)
    parser.add_argument("--pet-tree-click-y", type=float, default=None)
    return parser.parse_args()


def main() -> None:
    print(json.dumps(asyncio.run(capture(parse_args())), ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
