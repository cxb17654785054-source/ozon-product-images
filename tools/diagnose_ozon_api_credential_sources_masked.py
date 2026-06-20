"""Diagnose Ozon credential source priority without exposing secrets."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import settings  # noqa: E402
from tools.check_ozon_api_credentials_masked import mask_secret  # noqa: E402


ENV_CLIENT_ID = "OZON_CLIENT_ID"
ENV_API_KEY = "OZON_API_KEY"
ENV_API_BASE = "OZON_API_BASE"
DOTENV_PATH = PROJECT_ROOT / ".env"


def _value_report(value: str | None) -> dict:
    return {
        "present": bool(value),
        "masked": mask_secret(value),
        "length": len(value or ""),
    }


def _parse_dotenv_values(dotenv_path: Path) -> dict[str, str]:
    if not dotenv_path.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key not in {ENV_CLIENT_ID, ENV_API_KEY, ENV_API_BASE}:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def _source_diagnosis(
    *,
    process_api_key: str | None,
    dotenv_api_key: str | None,
    resolved_api_key: str | None,
) -> tuple[str, str]:
    if process_api_key and resolved_api_key == process_api_key:
        if dotenv_api_key and dotenv_api_key != process_api_key:
            return (
                "process_env_overrides_dotenv",
                "process env contains the resolved Ozon API key and overrides .env",
            )
        return (
            "process_env",
            "process env contains the resolved Ozon API key",
        )
    if dotenv_api_key and resolved_api_key == dotenv_api_key:
        return (
            "dotenv",
            ".env contains the resolved Ozon API key",
        )
    if process_api_key and dotenv_api_key and process_api_key != dotenv_api_key:
        return (
            "unresolved_mismatch",
            "process env and .env differ, but settings did not match either source",
        )
    if not process_api_key and not dotenv_api_key and resolved_api_key:
        return (
            "settings_other_source",
            "settings resolved an Ozon API key from a source outside process env and .env",
        )
    return (
        "not_configured",
        "no Ozon API key found in process env, .env, or resolved settings",
    )


def build_credential_source_diagnostic(
    *,
    env: dict[str, str] | None = None,
    dotenv_path: Path = DOTENV_PATH,
    resolved_client_id: str | None = None,
    resolved_api_key: str | None = None,
    resolved_api_base: str | None = None,
) -> dict:
    env = dict(os.environ if env is None else env)
    dotenv_values = _parse_dotenv_values(dotenv_path)
    resolved_client_id = settings.ozon_client_id if resolved_client_id is None else resolved_client_id
    resolved_api_key = settings.ozon_api_key if resolved_api_key is None else resolved_api_key
    resolved_api_base = settings.ozon_api_base if resolved_api_base is None else resolved_api_base

    process_api_key = env.get(ENV_API_KEY)
    dotenv_api_key = dotenv_values.get(ENV_API_KEY)
    source_priority, diagnosis = _source_diagnosis(
        process_api_key=process_api_key,
        dotenv_api_key=dotenv_api_key,
        resolved_api_key=resolved_api_key,
    )

    return {
        "process_env": {
            "OZON_CLIENT_ID_present": bool(env.get(ENV_CLIENT_ID)),
            "OZON_CLIENT_ID_masked": mask_secret(env.get(ENV_CLIENT_ID)),
            "OZON_CLIENT_ID_length": len(env.get(ENV_CLIENT_ID, "")),
            "OZON_API_KEY_present": bool(process_api_key),
            "OZON_API_KEY_masked": mask_secret(process_api_key),
            "OZON_API_KEY_length": len(process_api_key or ""),
            "OZON_API_BASE_present": bool(env.get(ENV_API_BASE)),
            "OZON_API_BASE_host": urlparse(env.get(ENV_API_BASE, "")).netloc,
        },
        "dotenv": {
            "file_exists": dotenv_path.exists(),
            "OZON_CLIENT_ID_present": ENV_CLIENT_ID in dotenv_values,
            "OZON_CLIENT_ID_masked": mask_secret(dotenv_values.get(ENV_CLIENT_ID)),
            "OZON_CLIENT_ID_length": len(dotenv_values.get(ENV_CLIENT_ID, "")),
            "OZON_API_KEY_present": ENV_API_KEY in dotenv_values,
            "OZON_API_KEY_masked": mask_secret(dotenv_api_key),
            "OZON_API_KEY_length": len(dotenv_api_key or ""),
            "OZON_API_BASE_present": ENV_API_BASE in dotenv_values,
            "OZON_API_BASE_host": urlparse(dotenv_values.get(ENV_API_BASE, "")).netloc,
        },
        "settings_resolved": {
            "client_id_present": bool(resolved_client_id),
            "client_id_masked": mask_secret(resolved_client_id),
            "client_id_length": len(resolved_client_id or ""),
            "api_key_present": bool(resolved_api_key),
            "api_key_masked": mask_secret(resolved_api_key),
            "api_key_length": len(resolved_api_key or ""),
            "base_url_host": urlparse(resolved_api_base or "").netloc,
            "source_priority": source_priority,
        },
        "diagnosis": diagnosis,
        "ozon_api_called": False,
        "product_import_performed": False,
        "stock_update_performed": False,
    }


def main() -> int:
    print(json.dumps(build_credential_source_diagnostic(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
