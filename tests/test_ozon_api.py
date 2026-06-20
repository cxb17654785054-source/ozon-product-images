import json

import httpx

from app.config import settings
from app.services import ozon_api
from app.services.ozon_api import OzonSellerInternalAPI
from app.services.ozon_api import OzonAPIClient
from tools.check_ozon_api_credentials_masked import build_masked_credential_report, mask_secret
from tools.diagnose_ozon_api_credential_sources_masked import build_credential_source_diagnostic


def test_parse_current_ozon_keyword_table_row():
    api = OzonSellerInternalAPI()

    item = api._parse_table_cells_to_item([
        "бутылка для воды",
        "34\u00a0124",
        "-",
        "6\u00a0956",
        "20,38%",
        "3\u00a0998",
        "7,42%",
        "453\u00a0₽",
        "48",
        "26",
        "",
    ])
    keywords = api._parse_items_to_keywords([item])

    assert item["query"] == "бутылка для воды"
    assert item["count"] == 34124
    assert item["ord"] == 3998
    assert item["avgCaRub"] == 453
    assert item["uniqSellers"] == 26
    assert item["searchUsersToOrdUsers"] == 7.42
    assert keywords[0].search_count == 34124
    assert keywords[0].seller_count == 26
    assert keywords[0].avg_price_rub == 453


def test_parse_ozon_keyword_table_rejects_short_rows():
    api = OzonSellerInternalAPI()

    assert api._parse_table_cells_to_item(["only", "two"]) is None


def test_search_script_uses_native_input_setter_for_react_controlled_field():
    api = OzonSellerInternalAPI()

    script = api._build_search_input_script("бутылка для воды")

    assert "HTMLInputElement.prototype" in script
    assert "InputEvent" in script
    assert "Clear stale query before typing" in script
    assert "清空筛选器" in script


async def test_category_attributes_use_description_category_and_type_payload(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": []}

    monkeypatch.setattr(client, "_post", fake_post)

    await client.get_category_attributes(123456, 98765, language="RU")

    assert calls == [
        (
            "v1/description-category/attribute",
            {
                "description_category_id": 123456,
                "type_id": 98765,
                "language": "RU",
            },
        )
    ]


async def test_get_category_tree_uses_description_category_tree_endpoint(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": []}

    monkeypatch.setattr(client, "_post", fake_post)

    await client.get_category_tree()

    assert calls == [
        (
            "v1/description-category/tree",
            {"language": "DEFAULT"},
        )
    ]


async def test_category_attribute_values_use_paged_dictionary_payload(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": []}

    monkeypatch.setattr(client, "_post", fake_post)

    await client.get_category_attribute_values(
        description_category_id=123456,
        type_id=98765,
        attribute_id=85,
        language="RU",
        last_value_id=971082156,
        limit=1000,
    )

    assert calls == [
        (
            "v1/description-category/attribute/values",
            {
                "description_category_id": 123456,
                "type_id": 98765,
                "attribute_id": 85,
                "language": "RU",
                "last_value_id": 971082156,
                "limit": 1000,
            },
        )
    ]


async def test_create_product_uses_current_product_import_endpoint(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": {"task_id": 123}, "errors": []}

    monkeypatch.setattr(client, "_post", fake_post)

    result = await client.create_product([{"offer_id": "PLATFORM-42"}])

    assert result["result"]["task_id"] == 123
    assert calls == [
        (
            "v3/product/import",
            {"items": [{"offer_id": "PLATFORM-42"}]},
        )
    ]


async def test_get_product_import_status_uses_import_info_endpoint(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": {"items": [{"status": "imported"}]}}

    monkeypatch.setattr(client, "_post", fake_post)

    result = await client.get_product_import_status(4607560411)

    assert result["result"]["items"][0]["status"] == "imported"
    assert calls == [
        (
            "v1/product/import/info",
            {"task_id": 4607560411},
        )
    ]


async def test_get_product_info_limit_uses_upload_quota_endpoint(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": {"daily_create": {"limit": 10, "usage": 1}}}

    monkeypatch.setattr(client, "_post", fake_post)

    result = await client.get_product_info_limit()

    assert result["result"]["daily_create"]["limit"] == 10
    assert calls == [
        (
            "v4/product/info/limit",
            {},
        )
    ]


async def test_update_product_images_uses_picture_import_contract(monkeypatch):
    client = OzonAPIClient()
    calls = []
    images = [
        "https://example.test/main.jpg",
        "https://example.test/extra.png",
    ]

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": True}

    monkeypatch.setattr(client, "_post", fake_post)

    result = await client.update_product_images(5178756010, images)

    assert result["result"] is True
    assert calls == [
        (
            "v1/product/pictures/import",
            {
                "product_id": 5178756010,
                "images": images,
            },
        )
    ]


async def test_get_product_image_info_uses_picture_info_endpoint(monkeypatch):
    client = OzonAPIClient()
    calls = []

    async def fake_post(endpoint, payload, retries=2):
        calls.append((endpoint, payload))
        return {"result": {"items": []}}

    monkeypatch.setattr(client, "_post", fake_post)

    result = await client.get_product_image_info(5178756010)

    assert result["result"]["items"] == []
    assert calls == [
        (
            "v1/product/pictures/info",
            {"product_id": 5178756010},
        )
    ]


async def test_post_reports_non_json_response(monkeypatch):
    class FakeResponse:
        status_code = 502
        text = "not-json gateway response"

        def json(self):
            import json

            raise json.JSONDecodeError("bad json", self.text, 0)

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json, headers):
            return FakeResponse()

    monkeypatch.setattr("app.services.ozon_api.httpx.AsyncClient", FakeAsyncClient)

    client = OzonAPIClient()
    client.client_id = "test-client"
    client.api_key = "test-key"
    result = await client._post("v1/description-category/attribute", {"description_category_id": 1})

    assert result["error"] == "Ozon API returned a non-JSON response"
    assert result["status_code"] == 502
    assert result["endpoint"] == "v1/description-category/attribute"
    assert "test-key" not in result["body_preview"]


async def test_post_can_use_curl_transport_without_disabling_tls_verification(monkeypatch):
    async def fake_curl_post_json(url, payload, headers, timeout):
        assert url == "https://api-seller.ozon.ru/v1/seller/info"
        assert payload == {}
        assert headers["Api-Key"] == "test-key"
        return 200, '{"result":{"company":{"id":123}}}'

    monkeypatch.setattr(settings, "ozon_api_transport", "curl")
    monkeypatch.setattr("app.services.ozon_api._curl_post_json", fake_curl_post_json)

    client = OzonAPIClient()
    client.client_id = "test-client"
    client.api_key = "test-key"
    client.headers["Client-Id"] = "test-client"
    client.headers["Api-Key"] = "test-key"

    result = await client.get_seller_info()

    assert result["result"]["company"]["id"] == 123


async def test_post_can_use_powershell_transport_without_disabling_tls_verification(monkeypatch):
    async def fake_powershell_post_json(url, payload, headers, timeout):
        assert url == "https://api-seller.ozon.ru/v1/seller/info"
        assert payload == {}
        assert headers["Client-Id"] == "test-client"
        assert headers["Api-Key"] == "test-key"
        return 200, '{"result":{"company":{"id":456}}}'

    monkeypatch.setattr(settings, "ozon_api_transport", "powershell")
    monkeypatch.setattr("app.services.ozon_api._powershell_post_json", fake_powershell_post_json)

    client = OzonAPIClient()
    client.client_id = "test-client"
    client.api_key = "test-key"
    client.headers["Client-Id"] = "test-client"
    client.headers["Api-Key"] = "test-key"

    result = await client.get_seller_info()

    assert result["result"]["company"]["id"] == 456


async def test_powershell_transport_keeps_api_key_out_of_command_line(monkeypatch):
    captured = {}

    class FakeProcess:
        returncode = 0

        async def communicate(self, body):
            captured["body"] = body
            return b'{"result":{"ok":true}}\n__HTTP_STATUS__:200', b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        captured["args"] = args
        captured["env"] = kwargs["env"]
        return FakeProcess()

    monkeypatch.setattr("app.services.ozon_api.shutil.which", lambda name: "powershell.exe")
    monkeypatch.setattr("app.services.ozon_api.asyncio.create_subprocess_exec", fake_create_subprocess_exec)
    monkeypatch.setattr(settings, "ozon_api_proxy", "http://127.0.0.1:10808")

    status_code, response_text = await ozon_api._powershell_post_json(
        "https://api-seller.ozon.ru/v1/seller/info",
        {"ключ": "значение"},
        {"Client-Id": "test-client", "Api-Key": "secret-key"},
        30.0,
    )

    command_line = " ".join(captured["args"])
    assert status_code == 200
    assert response_text == '{"result":{"ok":true}}'
    assert b'"\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87"' in captured["body"]
    assert "secret-key" not in command_line
    assert captured["env"]["OZON_PS_API_KEY"] == "secret-key"
    assert captured["env"]["OZON_PS_PROXY"] == "http://127.0.0.1:10808"


async def test_powershell_transport_decodes_success_response_as_utf8(monkeypatch):
    class FakeProcess:
        returncode = 0

        async def communicate(self, body):
            response = '{"result":{"categories":[{"category_name":"Товары для животных"}]}}'
            return f"{response}\n__HTTP_STATUS__:200".encode("utf-8"), b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        return FakeProcess()

    monkeypatch.setattr("app.services.ozon_api.shutil.which", lambda name: "powershell.exe")
    monkeypatch.setattr("app.services.ozon_api.asyncio.create_subprocess_exec", fake_create_subprocess_exec)

    status_code, response_text = await ozon_api._powershell_post_json(
        "https://api-seller.ozon.ru/v1/description-category/tree",
        {},
        {"Client-Id": "test-client", "Api-Key": "secret-key"},
        30.0,
    )

    data = json.loads(response_text)
    assert status_code == 200
    assert data["result"]["categories"][0]["category_name"] == "Товары для животных"
    assert "Ð" not in response_text


async def test_curl_transport_keeps_api_key_out_of_command_line(monkeypatch):
    captured = {}

    class FakeProcess:
        returncode = 0

        async def communicate(self):
            return b'{"result":{"ok":true}}\n__HTTP_STATUS__:200', b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return FakeProcess()

    monkeypatch.setattr("app.services.ozon_api.shutil.which", lambda name: "curl.exe")
    monkeypatch.setattr("app.services.ozon_api.asyncio.create_subprocess_exec", fake_create_subprocess_exec)
    monkeypatch.setattr(settings, "ozon_api_proxy", "http://127.0.0.1:10808")

    status_code, response_text = await ozon_api._curl_post_json(
        "https://api-seller.ozon.ru/v1/seller/info",
        {"ключ": "значение"},
        {"Client-Id": "test-client", "Api-Key": "secret-key"},
        30.0,
    )

    command_line = " ".join(captured["args"])
    assert status_code == 200
    assert response_text == '{"result":{"ok":true}}'
    assert "secret-key" not in command_line
    assert "test-client" not in command_line
    assert captured["args"][1] == "--config"


def test_httpx_client_kwargs_use_explicit_proxy_without_env(monkeypatch):
    monkeypatch.setattr(settings, "ozon_api_proxy", "http://127.0.0.1:10808")
    monkeypatch.setattr(settings, "ozon_api_ca_bundle", "")

    kwargs = ozon_api._build_httpx_client_kwargs(httpx.Timeout(30.0, connect=10.0))

    assert kwargs["proxy"] == "http://127.0.0.1:10808"
    assert kwargs["trust_env"] is False
    assert "verify" not in kwargs


def test_masked_credential_report_does_not_expose_secret_values(monkeypatch):
    monkeypatch.setattr(settings, "ozon_client_id", "123456789012")
    monkeypatch.setattr(settings, "ozon_api_key", "abcd1234SECRETwxyz")
    monkeypatch.setattr(settings, "ozon_api_base", "https://api-seller.ozon.ru")

    report = build_masked_credential_report()
    serialized = json.dumps(report, ensure_ascii=False)

    assert mask_secret("abcd1234SECRETwxyz") == "abcd...wxyz"
    assert report["base_url_host"] == "api-seller.ozon.ru"
    assert report["headers"] == ["Client-Id", "Api-Key", "Content-Type"]
    assert report["headers_contain_client_id"] is True
    assert report["headers_contain_api_key"] is True
    assert report["content_type"] == "application/json"
    assert report["client_id_masked"] == "1234...9012"
    assert report["api_key_masked"] == "abcd...wxyz"
    assert report["ozon_api_called"] is False
    assert "abcd1234SECRETwxyz" not in serialized
    assert "123456789012" not in serialized


def test_credential_source_diagnostic_masks_process_env_over_dotenv(tmp_path):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "\n".join([
            "OZON_CLIENT_ID=dotenv-client",
            "OZON_API_KEY=dotenv-new-secret",
            "OZON_API_BASE=https://api-seller.ozon.ru",
        ]),
        encoding="utf-8",
    )
    env = {
        "OZON_CLIENT_ID": "process-client",
        "OZON_API_KEY": "process-old-secret",
        "OZON_API_BASE": "https://api-seller.ozon.ru",
    }

    report = build_credential_source_diagnostic(
        env=env,
        dotenv_path=dotenv_path,
        resolved_client_id="process-client",
        resolved_api_key="process-old-secret",
        resolved_api_base="https://api-seller.ozon.ru",
    )
    serialized = json.dumps(report, ensure_ascii=False)

    assert report["process_env"]["OZON_API_KEY_masked"] == "proc...cret"
    assert report["dotenv"]["OZON_API_KEY_masked"] == "dote...cret"
    assert report["settings_resolved"]["api_key_masked"] == "proc...cret"
    assert report["settings_resolved"]["source_priority"] == "process_env_overrides_dotenv"
    assert "process-old-secret" not in serialized
    assert "dotenv-new-secret" not in serialized


def test_credential_source_diagnostic_identifies_dotenv_source(tmp_path):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text("OZON_API_KEY=dotenv-only-secret\n", encoding="utf-8")

    report = build_credential_source_diagnostic(
        env={},
        dotenv_path=dotenv_path,
        resolved_api_key="dotenv-only-secret",
    )

    assert report["dotenv"]["file_exists"] is True
    assert report["settings_resolved"]["source_priority"] == "dotenv"
    assert report["diagnosis"] == ".env contains the resolved Ozon API key"
