"""Safely inspect Ozon API credential wiring without calling Ozon."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.ozon_api import OzonAPIClient  # noqa: E402


ENV_CLIENT_ID = "OZON_CLIENT_ID"
ENV_API_KEY = "OZON_API_KEY"
ENV_API_BASE = "OZON_API_BASE"


def mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 8:
        return "***"
    return f"{value[:4]}...{value[-4:]}"


def build_masked_credential_report() -> dict:
    client = OzonAPIClient()
    parsed_base_url = urlparse(client.base_url or "")
    header_names = list(client.headers.keys())

    return {
        "base_url_host": parsed_base_url.netloc,
        "base_url_scheme": parsed_base_url.scheme,
        "headers": header_names,
        "headers_contain_client_id": "Client-Id" in client.headers,
        "headers_contain_api_key": "Api-Key" in client.headers,
        "content_type": client.headers.get("Content-Type"),
        "endpoint_construction": "base_url + '/' + endpoint",
        "client_id_present": bool(client.client_id),
        "client_id_masked": mask_secret(client.client_id),
        "client_id_length": len(client.client_id or ""),
        "api_key_present": bool(client.api_key),
        "api_key_masked": mask_secret(client.api_key),
        "api_key_length": len(client.api_key or ""),
        "credential_source": "app.config.settings via pydantic environment/.env",
        "env_names": {
            "client_id": ENV_CLIENT_ID,
            "api_key": ENV_API_KEY,
            "api_base": ENV_API_BASE,
        },
        "process_environment_present": {
            "client_id": bool(os.environ.get(ENV_CLIENT_ID)),
            "api_key": bool(os.environ.get(ENV_API_KEY)),
            "api_base": bool(os.environ.get(ENV_API_BASE)),
        },
        "ozon_api_called": False,
        "product_import_performed": False,
        "stock_update_performed": False,
    }


def main() -> int:
    print(json.dumps(build_masked_credential_report(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
