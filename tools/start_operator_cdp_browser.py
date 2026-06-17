# -*- coding: utf-8 -*-
"""Start the dedicated Ozon Operator Chrome CDP window."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.check_operator_cdp_readiness import _get_json, _join_cdp_url


DEFAULT_CDP_URL = "http://127.0.0.1:9222"
DEFAULT_SELLER_URL = "https://seller.ozon.ru/"
DEFAULT_USER_DATA_DIR_NAME = "OzonOperatorChromeCDP"


def default_user_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / DEFAULT_USER_DATA_DIR_NAME
    return Path.home() / "AppData" / "Local" / DEFAULT_USER_DATA_DIR_NAME


def build_chrome_args(
    *,
    cdp_port: int = 9222,
    user_data_dir: Path | str | None = None,
    seller_url: str = DEFAULT_SELLER_URL,
) -> list[str]:
    profile_arg = str(user_data_dir or default_user_data_dir())
    return [
        f"--remote-debugging-port={cdp_port}",
        "--remote-debugging-address=127.0.0.1",
        f"--user-data-dir={profile_arg}",
        "--no-first-run",
        "--new-window",
        seller_url,
    ]


def find_chrome_executable() -> str:
    candidates = [
        shutil.which("chrome.exe"),
        shutil.which("chrome"),
        str(Path(os.environ.get("ProgramFiles", "")) / "Google" / "Chrome" / "Application" / "chrome.exe"),
        str(Path(os.environ.get("ProgramFiles(x86)", "")) / "Google" / "Chrome" / "Application" / "chrome.exe"),
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return "chrome.exe"


async def is_cdp_reachable(
    cdp_url: str,
    *,
    timeout_seconds: float = 2.0,
    client: httpx.AsyncClient | None = None,
) -> bool:
    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(timeout=timeout_seconds)
    try:
        status, payload = await _get_json(client, _join_cdp_url(cdp_url, "/json/version"))
        return status == "ok" and isinstance(payload, dict)
    finally:
        if owns_client:
            await client.aclose()


async def wait_for_cdp(
    cdp_url: str,
    *,
    wait_seconds: float,
    poll_interval_seconds: float,
    timeout_seconds: float,
) -> bool:
    deadline = asyncio.get_running_loop().time() + max(wait_seconds, 0.0)
    while True:
        if await is_cdp_reachable(cdp_url, timeout_seconds=timeout_seconds):
            return True
        if asyncio.get_running_loop().time() >= deadline:
            return False
        await asyncio.sleep(max(poll_interval_seconds, 0.1))


async def start_operator_cdp_browser(
    *,
    cdp_url: str = DEFAULT_CDP_URL,
    cdp_port: int = 9222,
    seller_url: str = DEFAULT_SELLER_URL,
    user_data_dir: Path | str | None = None,
    wait_seconds: float = 5.0,
    poll_interval_seconds: float = 0.5,
    timeout_seconds: float = 2.0,
    popen: Callable[[Sequence[str]], Any] | None = None,
    initial_client: httpx.AsyncClient | None = None,
    chrome_executable: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "already_running": False,
        "started": False,
        "cdp_reachable": False,
        "cdp_url": cdp_url.rstrip("/"),
        "seller_url": seller_url,
        "user_data_dir_set": True,
        "launch_error": "",
        "recommended_next_action": "",
    }

    if await is_cdp_reachable(cdp_url, timeout_seconds=timeout_seconds, client=initial_client):
        result["already_running"] = True
        result["cdp_reachable"] = True
        result["recommended_next_action"] = "use_existing_cdp_browser"
        return result

    executable = chrome_executable or find_chrome_executable()
    args = [executable] + build_chrome_args(
        cdp_port=cdp_port,
        user_data_dir=user_data_dir,
        seller_url=seller_url,
    )
    launcher = popen or (lambda command: subprocess.Popen(command, close_fds=True))
    try:
        launcher(args)
    except OSError as exc:
        result["launch_error"] = exc.__class__.__name__
        result["recommended_next_action"] = "install Chrome or provide a Chrome executable on PATH"
        return result
    result["started"] = True
    result["cdp_reachable"] = await wait_for_cdp(
        cdp_url,
        wait_seconds=wait_seconds,
        poll_interval_seconds=poll_interval_seconds,
        timeout_seconds=timeout_seconds,
    )
    result["recommended_next_action"] = (
        "complete_manual_login_in_opened_chrome"
        if result["cdp_reachable"]
        else "check_whether_chrome_started_and_port_9222_is_available"
    )
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Start Ozon Operator Chrome with CDP on port 9222.")
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    parser.add_argument("--cdp-port", type=int, default=9222)
    parser.add_argument("--seller-url", default=DEFAULT_SELLER_URL)
    parser.add_argument("--user-data-dir", default=str(default_user_data_dir()))
    parser.add_argument("--wait-seconds", type=float, default=5.0)
    parser.add_argument("--poll-interval-seconds", type=float, default=0.5)
    parser.add_argument("--timeout-seconds", type=float, default=2.0)
    return parser


async def async_main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = await start_operator_cdp_browser(
        cdp_url=args.cdp_url,
        cdp_port=args.cdp_port,
        seller_url=args.seller_url,
        user_data_dir=args.user_data_dir,
        wait_seconds=args.wait_seconds,
        poll_interval_seconds=args.poll_interval_seconds,
        timeout_seconds=args.timeout_seconds,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["cdp_reachable"] else 1


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    sys.exit(main())
