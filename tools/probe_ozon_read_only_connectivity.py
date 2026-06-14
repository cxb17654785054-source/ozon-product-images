from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.ozon_read_only_probe import probe_ozon_read_only_connectivity


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Probe read-only Ozon Seller API connectivity.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--base-dir", default="data/listing_preflight")
    parser.add_argument("--attempts", type=int, default=5)
    parser.add_argument("--transport-order", default="powershell,curl")
    parser.add_argument("--sleep-seconds", type=float, default=0.0)
    return parser.parse_args()


async def main() -> int:
    args = parse_args()
    transports = tuple(item.strip() for item in args.transport_order.split(",") if item.strip())
    package_dir = Path(args.base_dir) / args.run_id
    report = await probe_ozon_read_only_connectivity(
        run_id=args.run_id,
        package_dir=package_dir,
        attempts=args.attempts,
        transport_order=transports,
        sleep_seconds=args.sleep_seconds,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["stable"] else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
