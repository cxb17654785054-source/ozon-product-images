import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.guarded_ozon_submit import (
    GuardedSubmitError,
    build_card_create_item,
    guarded_submit_preflight,
    load_guarded_submit_status,
)


def write_package(base_dir: Path, run_id: str, payload: dict, report: dict) -> Path:
    package_dir = base_dir / run_id
    package_dir.mkdir(parents=True)
    (package_dir / "payload.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    (package_dir / "preflight_report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    (package_dir / "operational_package.json").write_text(
        json.dumps(good_operational_package(), ensure_ascii=False), encoding="utf-8"
    )
    return package_dir


def good_payload(**overrides) -> dict:
    payload = {
        "offer_id": "PLATFORM-42",
        "name": "Лежанка для кошек мягкая 52 см",
        "description_category_id": 123456,
        "type_id": 98765,
        "price": "1490",
        "currency_code": "RUB",
        "vat": "0",
        "depth": 52,
        "width": 52,
        "height": 22,
        "dimension_unit": "cm",
        "weight": 650,
        "weight_unit": "g",
        "images": ["https://example.com/main.jpg"],
        "primary_image": "https://example.com/main.jpg",
        "attributes": [{"id": 8229, "values": [{"value": "полиэстер"}]}],
        "description": "Описание товара на русском языке.",
        "source": {"collected_product_id": 42},
    }
    payload.update(overrides)
    return payload


def good_report(**overrides) -> dict:
    report = {
        "score": 95,
        "quality_level": "HIGH",
        "ready_for_high_quality_submit": True,
        "blockers": [],
        "gate_summary": {
            "category_type": True,
            "required_attrs": True,
            "russian_content": True,
            "images": True,
            "logistics": True,
            "forbidden_text": True,
            "no_stock_mutation": True,
        },
        # P3: Add authorization_gate with READY status for real submit tests
        "authorization_gate": {
            "version": "listing_publish_authorization_gate_v1",
            "read_only": True,
            "product_id": 42,
            "dry_run_ready": True,
            "publish_allowed": True,
            "authorization_required": True,
            "authorization_status": "READY",
            "ozon_api_allowed": False,
            "would_publish": False,
            "blockers": [],
            "real_publish_blockers": [],
            "warehouse_ready": True,
            "stock_ready": True,
            "operator_authorization": True,
            "image_human_review_required": False,
            "safety_flags": {
                "ozon_api_allowed": False,
                "would_publish": False,
                "ozon_write_performed": False,
                "stock_write_performed": False,
                "price_write_performed": False,
                "warehouse_write_performed": False,
                "provider_calls_allowed": False,
                "db_write_allowed": False,
            },
        },
    }
    report.update(overrides)
    return report


def good_operational_package(**overrides) -> dict:
    package = {
        "package_version": "1.0.0",
        "ready_for_preflight": True,
        "blockers": [],
        "gates": {
            # Listing safety gates (hard blockers)
            "supply": True,
            "cost": True,
            "sku_stability": True,
            "supplier_stability": True,
            "logistics": True,
            "attributes": True,
            "listing_facts": True,
            "selling_points": True,
            "keywords": True,
            "title_quality": True,
            "content": True,
            "image_plan": True,
            "compliance": True,
            # Advisory market gates (warnings only)
            "market_evidence": True,
            "market_keyword_alignment": True,
            "content_keyword_alignment": True,
            "market_demand": True,
            "competition": True,
            "conversion": True,
            "profit": True,
            "profit_model": True,
            "blue_ocean": True,
            "risk_score": True,
            "ozon_price_band": True,
            "ozon_search_volume": True,
            "ozon_competition": True,
            "ozon_review_risk": True,
        },
    }
    package.update(overrides)
    return package


class FakeOzonClient:
    def __init__(self):
        self.items = []
        self.product_list_calls = []
        self.product_list_response = {"result": {"items": []}}

    def is_configured(self) -> bool:
        return True

    async def get_products(
        self,
        limit: int = 100,
        last_id: str = "",
        visibility: str = "ALL",
        offer_ids: list[str] | None = None,
        product_ids: list[int] | None = None,
    ) -> dict:
        self.product_list_calls.append(
            {
                "limit": limit,
                "last_id": last_id,
                "visibility": visibility,
                "offer_ids": offer_ids,
                "product_ids": product_ids,
            }
        )
        return self.product_list_response

    async def create_product(self, items: list[dict]) -> dict:
        self.items.extend(items)
        return {"result": {"task_id": 123}, "errors": []}


@pytest.fixture(autouse=True)
def verified_category_type_pair(monkeypatch):
    monkeypatch.setattr(
        "app.services.guarded_ozon_submit.validate_category_type_pair",
        lambda description_category_id, type_id: {
            "valid": True,
            "verified": True,
            "source": "test_official_tree",
            "cached_at": "2026-06-03T00:00:00Z",
        },
    )


class FlakyOzonClient(FakeOzonClient):
    def __init__(self, failures_before_success: int):
        super().__init__()
        self.failures_before_success = failures_before_success
        self.attempts = 0

    async def create_product(self, items: list[dict]) -> dict:
        self.attempts += 1
        if self.attempts <= self.failures_before_success:
            raise RuntimeError("temporary ozon failure")
        return await super().create_product(items)


class AlwaysFailingOzonClient(FakeOzonClient):
    def __init__(self):
        super().__init__()
        self.attempts = 0

    async def create_product(self, items: list[dict]) -> dict:
        self.attempts += 1
        raise RuntimeError("ozon unavailable")


class ApiErrorOzonClient(FakeOzonClient):
    async def create_product(self, items: list[dict]) -> dict:
        self.items.extend(items)
        return {"error": "Auth failed. Check Client ID and API Key"}


class ApiCodeErrorOzonClient(FakeOzonClient):
    async def create_product(self, items: list[dict]) -> dict:
        self.items.extend(items)
        return {"code": 3, "message": "Request validation error"}


class ApiValidationErrorsOzonClient(FakeOzonClient):
    def __init__(self, response: dict):
        super().__init__()
        self.response = response
        self.attempts = 0

    async def create_product(self, items: list[dict]) -> dict:
        self.attempts += 1
        self.items.extend(items)
        return self.response


class TransportErrorResultOzonClient(FakeOzonClient):
    async def create_product(self, items: list[dict]) -> dict:
        self.items.extend(items)
        return {
            "error": "Network error",
            "endpoint": "v3/product/import",
            "details": "[SSL: SSLV3_ALERT_HANDSHAKE_FAILURE] sslv3 alert handshake failure",
        }


def _canonical_json_hash(obj: dict) -> str:
    """Compute SHA-256 hash of canonical JSON (sort_keys, ensure_ascii=False, UTF-8)."""
    canonical = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_build_card_create_item_strips_stock_and_warehouse_fields():
    payload = good_payload(
        stock=10,
        stocks=[{"warehouse_id": 1, "stock": 10}],
        warehouse_id=1,
        nested={"stock": 99},
    )

    item = build_card_create_item(payload)
    serialized = json.dumps(item, ensure_ascii=False)

    assert "stock" not in item
    assert "stocks" not in item
    assert "warehouse_id" not in item
    assert "warehouse" not in item
    assert "stock" not in serialized.lower()
    assert item["offer_id"] == "PLATFORM-42"
    assert item["description_category_id"] == 123456


@pytest.mark.asyncio
async def test_dry_run_never_calls_ozon_and_persists_result(tmp_path):
    run_id = "LP-42-20260529010101"
    payload = good_payload()
    report = good_report()
    write_package(tmp_path, run_id, payload, report)
    client = FakeOzonClient()

    result = await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    assert result["success"] is True
    assert result["mode"] == "dry_run"
    assert result["ozon_write_performed"] is False
    assert result["price_write_performed"] is False
    assert result["stock_write_performed"] is False
    assert result["warehouse_write_performed"] is False
    assert client.items == []
    assert client.product_list_calls == []
    assert (tmp_path / run_id / "guarded_submit_dry_run.json").exists()
    # Audit fingerprint fields
    assert "payload_sha256" in result
    assert "preflight_report_sha256" in result
    assert "submit_item_sha256" in result
    # Verify hashes match file contents
    payload_bytes = (tmp_path / run_id / "payload.json").read_bytes()
    report_bytes = (tmp_path / run_id / "preflight_report.json").read_bytes()
    assert result["payload_sha256"] == hashlib.sha256(payload_bytes).hexdigest()
    assert result["preflight_report_sha256"] == hashlib.sha256(report_bytes).hexdigest()
    # Verify submit_item_sha256 matches canonical hash of build_card_create_item
    expected_item_hash = _canonical_json_hash(build_card_create_item(payload))
    assert result["submit_item_sha256"] == expected_item_hash


@pytest.mark.asyncio
async def test_dry_run_requires_ready_operational_package(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    (package_dir / "operational_package.json").unlink()
    client = FakeOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    assert exc.value.code == "operational_package_required"
    assert client.items == []


@pytest.mark.asyncio
async def test_dry_run_requires_complete_operational_gate_set(tmp_path):
    run_id = "LP-42-20260529010101"
    incomplete_package = good_operational_package()
    incomplete_package["gates"].pop("competition")
    write_package(tmp_path, run_id, good_payload(), good_report())
    (tmp_path / run_id / "operational_package.json").write_text(
        json.dumps(incomplete_package, ensure_ascii=False), encoding="utf-8"
    )
    client = FakeOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    assert exc.value.code == "operational_package_incomplete"
    assert "competition" in exc.value.message
    assert client.items == []


@pytest.mark.asyncio
async def test_real_submit_requires_exact_confirmation(tmp_path):
    run_id = "LP-42-20260529010101"
    write_package(tmp_path, run_id, good_payload(), good_report())
    client = FakeOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(run_id, tmp_path, mode="real", confirmation="yes", client=client)

    assert exc.value.code == "confirmation_required"
    assert client.items == []


@pytest.mark.asyncio
async def test_real_submit_calls_create_product_once_without_stock_fields(tmp_path):
    run_id = "LP-42-20260529010101"
    payload = good_payload(stock=1, warehouse_id=9)
    report = good_report()
    write_package(tmp_path, run_id, payload, report)
    client = FakeOzonClient()

    result = await guarded_submit_preflight(
        run_id,
        tmp_path,
        mode="real",
        confirmation=f"CREATE_CARD:{run_id}",
        client=client,
    )

    assert result["success"] is True
    assert result["mode"] == "real"
    assert result["ozon_write_performed"] is True
    assert client.product_list_calls == [
        {
            "limit": 100,
            "last_id": "",
            "visibility": "ALL",
            "offer_ids": ["PLATFORM-42"],
            "product_ids": None,
        }
    ]
    assert len(client.items) == 1
    assert "stock" not in json.dumps(client.items[0], ensure_ascii=False).lower()
    assert (tmp_path / run_id / "guarded_submit_result.json").exists()
    # Audit fingerprint fields
    assert "payload_sha256" in result
    assert "preflight_report_sha256" in result
    assert "submit_item_sha256" in result
    # Verify hashes match file contents
    payload_bytes = (tmp_path / run_id / "payload.json").read_bytes()
    report_bytes = (tmp_path / run_id / "preflight_report.json").read_bytes()
    assert result["payload_sha256"] == hashlib.sha256(payload_bytes).hexdigest()
    assert result["preflight_report_sha256"] == hashlib.sha256(report_bytes).hexdigest()
    # Verify submit_item_sha256 matches canonical hash of build_card_create_item
    expected_item_hash = _canonical_json_hash(build_card_create_item(payload))
    assert result["submit_item_sha256"] == expected_item_hash


@pytest.mark.asyncio
async def test_real_submit_blocks_existing_offer_id_before_create_product(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    client = FakeOzonClient()
    client.product_list_response = {
        "result": {
            "items": [
                {
                    "offer_id": "PLATFORM-42",
                    "product_id": 4831438063,
                    "is_archived": True,
                    "visibility": "ALL",
                }
            ]
        }
    }

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
        )

    assert exc.value.code == "offer_id_already_exists"
    assert client.product_list_calls == [
        {
            "limit": 100,
            "last_id": "",
            "visibility": "ALL",
            "offer_ids": ["PLATFORM-42"],
            "product_ids": None,
        }
    ]
    assert client.items == []
    assert not (package_dir / "guarded_submit_result.json").exists()
    report = json.loads(
        (package_dir / "guarded_submit_existing_offer_block_report.json").read_text(encoding="utf-8")
    )
    assert report["success"] is False
    assert report["error_type"] == "existing_offer_id"
    assert report["offer_id"] == "PLATFORM-42"
    assert report["matched_product"]["product_id"] == 4831438063
    assert report["matched_product"]["is_archived"] is True
    assert report["endpoint"] == "v3/product/list"
    assert report["manual_confirmation_required"] is True
    assert report["ozon_write_performed"] is False
    assert report["price_write_performed"] is False
    assert report["stock_write_performed"] is False
    assert report["warehouse_write_performed"] is False
    assert report["no_stock_mutation"] is True
    assert "unique offer_id" in report["recommended_next_action"]


@pytest.mark.asyncio
async def test_real_submit_blocks_missing_category_type_before_ozon_call(tmp_path):
    run_id = "LP-42-20260529010101"
    payload = good_payload(description_category_id=None, type_id=0)
    write_package(tmp_path, run_id, payload, good_report())
    client = FakeOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
        )

    assert exc.value.code == "submit_item_invalid"
    assert client.items == []
    assert not (tmp_path / run_id / "guarded_submit_result.json").exists()


@pytest.mark.asyncio
async def test_submit_blocks_invalid_category_type_pair_before_dry_run_or_ozon_call(tmp_path, monkeypatch):
    run_id = "LP-42-20260529010101"
    payload = good_payload(description_category_id=17031139, type_id=90406)
    write_package(tmp_path, run_id, payload, good_report())
    client = FakeOzonClient()
    monkeypatch.setattr(
        "app.services.guarded_ozon_submit.validate_category_type_pair",
        lambda description_category_id, type_id: {
            "valid": False,
            "verified": True,
            "error_code": "category_type_pair_not_in_official_tree",
        },
    )

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    assert exc.value.code == "category_type_pair_invalid"
    assert client.items == []
    assert not (tmp_path / run_id / "guarded_submit_dry_run.json").exists()
    assert not (tmp_path / run_id / "guarded_submit_result.json").exists()


@pytest.mark.asyncio
async def test_real_submit_is_idempotent_when_result_exists(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    existing = {
        "success": True,
        "mode": "real",
        "ozon_write_performed": True,
        "idempotent": False,
        "payload_sha256": "existing_payload_hash",
        "preflight_report_sha256": "existing_report_hash",
        "submit_item_sha256": "existing_item_hash",
    }
    (package_dir / "guarded_submit_result.json").write_text(json.dumps(existing), encoding="utf-8")
    client = FakeOzonClient()

    result = await guarded_submit_preflight(
        run_id,
        tmp_path,
        mode="real",
        confirmation=f"CREATE_CARD:{run_id}",
        client=client,
    )

    assert result["idempotent"] is True
    assert result["ozon_write_performed"] is False
    assert client.items == []
    assert client.product_list_calls == []
    # Idempotent replay must preserve original audit fields unchanged
    assert result["payload_sha256"] == "existing_payload_hash"
    assert result["preflight_report_sha256"] == "existing_report_hash"
    assert result["submit_item_sha256"] == "existing_item_hash"


@pytest.mark.asyncio
async def test_real_submit_retries_transient_ozon_failure_then_persists_result(tmp_path):
    run_id = "LP-42-20260529010101"
    write_package(tmp_path, run_id, good_payload(), good_report())
    client = FlakyOzonClient(failures_before_success=2)

    result = await guarded_submit_preflight(
        run_id,
        tmp_path,
        mode="real",
        confirmation=f"CREATE_CARD:{run_id}",
        client=client,
        retry_delays=(0, 0),
    )

    assert result["success"] is True
    assert result["ozon_write_performed"] is True
    assert result["retry_attempts"] == 3
    assert client.attempts == 3
    assert len(client.items) == 1
    assert not (tmp_path / run_id / "guarded_submit_circuit.json").exists()


@pytest.mark.asyncio
async def test_real_submit_rejects_api_error_result_without_persisting_result(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    client = ApiErrorOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
            retry_delays=(0, 0),
            circuit_failure_threshold=1,
            circuit_cooldown_seconds=300,
        )

    assert exc.value.code == "ozon_api_validation_failed"
    assert client.items
    assert not (package_dir / "guarded_submit_result.json").exists()
    error_report = json.loads((package_dir / "guarded_submit_error_report.json").read_text(encoding="utf-8"))
    assert error_report["manual_confirmation_required"] is True
    assert error_report["repair_suggestions"][0]["action"] == "manual_operator_review"


@pytest.mark.asyncio
async def test_real_submit_rejects_api_code_message_result_without_persisting_result(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    client = ApiCodeErrorOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
            retry_delays=(0, 0),
            circuit_failure_threshold=1,
            circuit_cooldown_seconds=300,
        )

    assert exc.value.code == "ozon_api_validation_failed"
    assert client.items
    assert not (package_dir / "guarded_submit_result.json").exists()
    error_report = json.loads((package_dir / "guarded_submit_error_report.json").read_text(encoding="utf-8"))
    assert error_report["manual_confirmation_required"] is True
    assert error_report["repair_suggestions"][0]["action"] == "manual_operator_review"


@pytest.mark.asyncio
async def test_real_submit_writes_repair_report_for_required_attribute_ozon_validation_error(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    client = ApiValidationErrorsOzonClient(
        {
            "errors": [
                {
                    "code": "ATTRIBUTE_REQUIRED",
                    "field": "attributes.8229",
                    "message": "Required attribute is missing",
                }
            ]
        }
    )

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
            retry_delays=(0, 0),
            circuit_failure_threshold=1,
            circuit_cooldown_seconds=300,
        )

    assert exc.value.code == "ozon_api_validation_failed"
    assert client.attempts == 1
    assert not (package_dir / "guarded_submit_result.json").exists()
    assert not (package_dir / "guarded_submit_circuit.json").exists()
    report = json.loads((package_dir / "guarded_submit_error_report.json").read_text(encoding="utf-8"))
    assert report["success"] is False
    assert report["manual_confirmation_required"] is True
    assert report["ozon_write_performed"] is False
    assert report["price_write_performed"] is False
    assert report["stock_write_performed"] is False
    assert report["warehouse_write_performed"] is False
    assert report["error_type"] == "ozon_api_validation"
    assert report["ozon_errors"][0]["field"] == "attributes.8229"
    assert report["repair_suggestions"][0]["action"] == "repair_required_attribute"
    assert report["repair_suggestions"][0]["field"] == "attributes.8229"


@pytest.mark.asyncio
async def test_real_submit_preserves_unknown_ozon_error_payload_for_manual_review(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    raw_response = {"code": "SOMETHING_NEW", "message": "Undocumented Ozon response", "details": {"x": 1}}
    client = ApiValidationErrorsOzonClient(raw_response)

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
            retry_delays=(0, 0),
        )

    assert exc.value.code == "ozon_api_validation_failed"
    assert client.attempts == 1
    assert not (package_dir / "guarded_submit_result.json").exists()
    report = json.loads((package_dir / "guarded_submit_error_report.json").read_text(encoding="utf-8"))
    assert report["manual_confirmation_required"] is True
    assert report["raw_ozon_response"] == raw_response
    assert report["repair_suggestions"][0]["action"] == "manual_operator_review"


@pytest.mark.asyncio
async def test_real_submit_opens_circuit_after_repeated_ozon_failures(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    client = AlwaysFailingOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
            retry_delays=(0, 0),
            circuit_failure_threshold=1,
            circuit_cooldown_seconds=300,
        )

    assert exc.value.code == "ozon_submit_failed"
    assert client.attempts == 3
    circuit = json.loads((package_dir / "guarded_submit_circuit.json").read_text(encoding="utf-8"))
    assert circuit["state"] == "open"
    assert circuit["failure_count"] == 1
    assert circuit["last_error_type"] == "RuntimeError"
    assert not (package_dir / "guarded_submit_result.json").exists()


@pytest.mark.asyncio
async def test_real_submit_treats_wrapped_network_error_as_transport_failure(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    client = TransportErrorResultOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
            retry_delays=(),
            circuit_failure_threshold=1,
            circuit_cooldown_seconds=300,
        )

    assert exc.value.code == "ozon_submit_failed"
    assert client.items
    assert not (package_dir / "guarded_submit_result.json").exists()
    assert not (package_dir / "guarded_submit_error_report.json").exists()
    circuit = json.loads((package_dir / "guarded_submit_circuit.json").read_text(encoding="utf-8"))
    assert circuit["state"] == "open"
    assert circuit["last_error_type"] == "OzonApiTransportResultError"


@pytest.mark.asyncio
async def test_real_submit_blocks_immediately_when_circuit_is_open(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    circuit = {
        "state": "open",
        "failure_count": 3,
        "opened_at": "2026-05-29T00:00:00Z",
        "cooldown_until": "2999-01-01T00:00:00Z",
        "last_error_type": "RuntimeError",
        "last_error": "prior failure",
    }
    (package_dir / "guarded_submit_circuit.json").write_text(json.dumps(circuit), encoding="utf-8")
    client = AlwaysFailingOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
            retry_delays=(0, 0),
        )

    assert exc.value.code == "ozon_circuit_open"
    assert client.attempts == 0


@pytest.mark.asyncio
async def test_real_submit_idempotent_result_bypasses_open_circuit(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = write_package(tmp_path, run_id, good_payload(), good_report())
    existing = {"success": True, "mode": "real", "ozon_write_performed": True, "idempotent": False}
    circuit = {
        "state": "open",
        "failure_count": 3,
        "opened_at": "2026-05-29T00:00:00Z",
        "cooldown_until": "2999-01-01T00:00:00Z",
    }
    (package_dir / "guarded_submit_result.json").write_text(json.dumps(existing), encoding="utf-8")
    (package_dir / "guarded_submit_circuit.json").write_text(json.dumps(circuit), encoding="utf-8")
    client = AlwaysFailingOzonClient()

    result = await guarded_submit_preflight(
        run_id,
        tmp_path,
        mode="real",
        confirmation=f"CREATE_CARD:{run_id}",
        client=client,
        retry_delays=(0, 0),
    )

    assert result["idempotent"] is True
    assert result["ozon_write_performed"] is False
    assert client.attempts == 0


@pytest.mark.asyncio
async def test_real_submit_blocks_not_ready_preflight(tmp_path):
    run_id = "LP-42-20260529010101"
    report = good_report(ready_for_high_quality_submit=False, blockers=["missing required attrs"])
    write_package(tmp_path, run_id, good_payload(), report)
    client = FakeOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="real",
            confirmation=f"CREATE_CARD:{run_id}",
            client=client,
        )

    assert exc.value.code == "preflight_not_ready"
    assert client.items == []


def test_guarded_submit_endpoint_dry_run_records_without_ozon_write(tmp_path, monkeypatch):
    run_id = "LP-42-20260529010101"
    write_package(tmp_path, run_id, good_payload(), good_report())
    monkeypatch.setattr("app.routers.listing_preflight.PREFLIGHT_DIR", tmp_path)

    client = TestClient(app)
    response = client.post(
        f"/api/listing-preflight/{run_id}/guarded-submit",
        json={"mode": "dry_run"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["ozon_write_performed"] is False
    assert (tmp_path / run_id / "guarded_submit_dry_run.json").exists()


def test_guarded_submit_endpoint_real_requires_confirmation(tmp_path, monkeypatch):
    run_id = "LP-42-20260529010101"
    write_package(tmp_path, run_id, good_payload(), good_report())
    monkeypatch.setattr("app.routers.listing_preflight.PREFLIGHT_DIR", tmp_path)

    client = TestClient(app)
    response = client.post(
        f"/api/listing-preflight/{run_id}/guarded-submit",
        json={"mode": "real", "confirmation": "wrong"},
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "confirmation_required"
    assert f"CREATE_CARD:{run_id}" in detail["message"]


def test_load_guarded_submit_status_no_result_files_before_dry_run(tmp_path):
    run_id = "LP-42-20260529010101"
    write_package(tmp_path, run_id, good_payload(), good_report())

    status = load_guarded_submit_status(run_id, tmp_path)

    assert status["success"] is True
    assert status["package_exists"] is True
    assert status["dry_run_file_exists"] is False
    assert status["real_result_file_exists"] is False
    assert status["dry_run"] is None
    assert status["real_result"] is None
    # New fields for current audit comparison
    assert status["current_audit"] is not None
    assert status["dry_run_matches_current_package"] is None
    assert status["real_result_matches_current_package"] is None


@pytest.mark.asyncio
async def test_load_guarded_submit_status_returns_dry_run_after_dry_run(tmp_path):
    run_id = "LP-42-20260529010101"
    write_package(tmp_path, run_id, good_payload(), good_report())
    client = FakeOzonClient()

    await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    status = load_guarded_submit_status(run_id, tmp_path)
    assert status["dry_run_file_exists"] is True
    assert status["dry_run"]["success"] is True
    assert status["dry_run"]["mode"] == "dry_run"
    assert status["dry_run"]["ozon_write_performed"] is False


def test_guarded_submit_status_endpoint_returns_dry_run_after_endpoint_dry_run(tmp_path, monkeypatch):
    run_id = "LP-42-20260529010101"
    write_package(tmp_path, run_id, good_payload(), good_report())
    monkeypatch.setattr("app.routers.listing_preflight.PREFLIGHT_DIR", tmp_path)

    client = TestClient(app)
    post_response = client.post(
        f"/api/listing-preflight/{run_id}/guarded-submit",
        json={"mode": "dry_run"},
    )
    assert post_response.status_code == 200

    get_response = client.get(f"/api/listing-preflight/{run_id}/guarded-submit")
    assert get_response.status_code == 200
    data = get_response.json()
    assert data["success"] is True
    assert data["package_exists"] is True
    assert data["dry_run_file_exists"] is True
    assert data["dry_run"]["success"] is True
    assert data["dry_run"]["mode"] == "dry_run"


def test_guarded_submit_status_endpoint_404_for_missing_package(tmp_path, monkeypatch):
    run_id = "LP-99-20260529999999"
    monkeypatch.setattr("app.routers.listing_preflight.PREFLIGHT_DIR", tmp_path)

    client = TestClient(app)
    response = client.get(f"/api/listing-preflight/{run_id}/guarded-submit")

    assert response.status_code == 404
    detail = response.json()["detail"]
    assert detail["code"] == "package_not_found"


def test_load_guarded_submit_status_raises_404_for_missing_package(tmp_path):
    run_id = "LP-99-20260529999999"

    with pytest.raises(GuardedSubmitError) as exc:
        load_guarded_submit_status(run_id, tmp_path)

    assert exc.value.code == "package_not_found"
    assert exc.value.status_code == 404


def test_load_guarded_submit_status_raises_404_for_missing_payload_file(tmp_path):
    run_id = "LP-42-20260529010101"
    package_dir = tmp_path / run_id
    package_dir.mkdir()
    (package_dir / "preflight_report.json").write_text(json.dumps(good_report()), encoding="utf-8")

    with pytest.raises(GuardedSubmitError) as exc:
        load_guarded_submit_status(run_id, tmp_path)

    assert exc.value.code == "package_not_found"
    assert exc.value.status_code == 404


def test_load_guarded_submit_status_current_audit_before_dry_run(tmp_path):
    """Status before dry-run returns current_audit and dry_run_matches_current_package is null."""
    run_id = "LP-42-20260529010101"
    payload = good_payload()
    report = good_report()
    write_package(tmp_path, run_id, payload, report)

    status = load_guarded_submit_status(run_id, tmp_path)

    assert status["current_audit"] is not None
    assert "payload_sha256" in status["current_audit"]
    assert "preflight_report_sha256" in status["current_audit"]
    assert "submit_item_sha256" in status["current_audit"]
    # Verify current_audit hashes match actual file contents
    payload_bytes = (tmp_path / run_id / "payload.json").read_bytes()
    report_bytes = (tmp_path / run_id / "preflight_report.json").read_bytes()
    assert status["current_audit"]["payload_sha256"] == hashlib.sha256(payload_bytes).hexdigest()
    assert status["current_audit"]["preflight_report_sha256"] == hashlib.sha256(report_bytes).hexdigest()
    expected_item_hash = _canonical_json_hash(build_card_create_item(payload))
    assert status["current_audit"]["submit_item_sha256"] == expected_item_hash
    # No dry_run yet, so comparison is null
    assert status["dry_run_matches_current_package"] is None
    assert status["real_result_matches_current_package"] is None


@pytest.mark.asyncio
async def test_load_guarded_submit_status_matches_true_after_dry_run(tmp_path):
    """Status after dry-run returns dry_run_matches_current_package true when unchanged."""
    run_id = "LP-42-20260529010101"
    payload = good_payload()
    report = good_report()
    write_package(tmp_path, run_id, payload, report)
    client = FakeOzonClient()

    await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    status = load_guarded_submit_status(run_id, tmp_path)
    assert status["dry_run_matches_current_package"] is True
    assert status["real_result_matches_current_package"] is None
    # current_audit must match dry_run persisted hashes
    assert status["current_audit"]["payload_sha256"] == status["dry_run"]["payload_sha256"]
    assert status["current_audit"]["preflight_report_sha256"] == status["dry_run"]["preflight_report_sha256"]
    assert status["current_audit"]["submit_item_sha256"] == status["dry_run"]["submit_item_sha256"]


@pytest.mark.asyncio
async def test_load_guarded_submit_status_matches_false_after_payload_modified(tmp_path):
    """Modifying payload.json after dry-run makes dry_run_matches_current_package false."""
    run_id = "LP-42-20260529010101"
    payload = good_payload()
    report = good_report()
    write_package(tmp_path, run_id, payload, report)
    client = FakeOzonClient()

    await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    # Modify payload.json after dry-run
    modified_payload = good_payload(price="1990")  # changed price
    (tmp_path / run_id / "payload.json").write_text(
        json.dumps(modified_payload, ensure_ascii=False), encoding="utf-8"
    )

    status = load_guarded_submit_status(run_id, tmp_path)
    assert status["dry_run_matches_current_package"] is False
    # current_audit payload and submit hashes should differ from dry_run
    assert status["current_audit"]["payload_sha256"] != status["dry_run"]["payload_sha256"]
    assert status["current_audit"]["submit_item_sha256"] != status["dry_run"]["submit_item_sha256"]
    # preflight_report unchanged, so its hash still matches
    assert status["current_audit"]["preflight_report_sha256"] == status["dry_run"]["preflight_report_sha256"]


@pytest.mark.asyncio
async def test_load_guarded_submit_status_real_result_matches_after_real_submit(tmp_path):
    """Status after real submit returns real_result_matches_current_package true when unchanged."""
    run_id = "LP-42-20260529010101"
    payload = good_payload()
    report = good_report()
    write_package(tmp_path, run_id, payload, report)
    client = FakeOzonClient()

    await guarded_submit_preflight(
        run_id, tmp_path, mode="real", confirmation=f"CREATE_CARD:{run_id}", client=client
    )

    status = load_guarded_submit_status(run_id, tmp_path)
    assert status["real_result_matches_current_package"] is True
    assert status["current_audit"]["payload_sha256"] == status["real_result"]["payload_sha256"]
    assert status["current_audit"]["preflight_report_sha256"] == status["real_result"]["preflight_report_sha256"]
    assert status["current_audit"]["submit_item_sha256"] == status["real_result"]["submit_item_sha256"]


# ============================================================================
# Advisory Gate Tests - Market gates should warn, not block
# ============================================================================


@pytest.mark.asyncio
async def test_dry_run_passes_with_advisory_gate_failures(tmp_path):
    """Advisory market gate failures should not block dry-run."""
    run_id = "LP-42-20260529010101"
    advisory_failed_package = good_operational_package()
    # Fail advisory market gates
    advisory_failed_package["gates"]["profit"] = False
    advisory_failed_package["gates"]["profit_model"] = False
    advisory_failed_package["gates"]["blue_ocean"] = False
    advisory_failed_package["gates"]["risk_score"] = False

    write_package(tmp_path, run_id, good_payload(), good_report())
    (tmp_path / run_id / "operational_package.json").write_text(
        json.dumps(advisory_failed_package, ensure_ascii=False), encoding="utf-8"
    )
    client = FakeOzonClient()

    result = await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    assert result["success"] is True
    assert result["mode"] == "dry_run"
    assert result["ozon_write_performed"] is False
    assert result["listing_safety_gate_failures"] == []
    assert set(result["advisory_gate_failures"]) == {"profit", "profit_model", "blue_ocean", "risk_score"}
    assert len(result["advisory_warnings"]) == 4
    assert client.items == []


@pytest.mark.asyncio
async def test_dry_run_blocks_listing_safety_gate_failures(tmp_path):
    """Listing safety gate failures should still block dry-run."""
    run_id = "LP-42-20260529010101"
    safety_failed_package = good_operational_package()
    # Fail listing safety gates
    safety_failed_package["gates"]["supply"] = False
    safety_failed_package["gates"]["attributes"] = False

    write_package(tmp_path, run_id, good_payload(), good_report())
    (tmp_path / run_id / "operational_package.json").write_text(
        json.dumps(safety_failed_package, ensure_ascii=False), encoding="utf-8"
    )
    client = FakeOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    assert exc.value.code == "operational_package_gate_failed"
    assert "supply" in exc.value.message
    assert "attributes" in exc.value.message
    assert client.items == []


@pytest.mark.asyncio
async def test_unknown_gate_failures_blocked_for_safety(tmp_path):
    """Unknown gate failures should be treated as blockers for safety."""
    run_id = "LP-42-20260529010101"
    unknown_gate_package = good_operational_package()
    # Add and fail an unknown gate
    unknown_gate_package["gates"]["unknown_future_gate"] = False

    write_package(tmp_path, run_id, good_payload(), good_report())
    (tmp_path / run_id / "operational_package.json").write_text(
        json.dumps(unknown_gate_package, ensure_ascii=False), encoding="utf-8"
    )
    client = FakeOzonClient()

    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    assert exc.value.code == "operational_package_unknown_gate_failed"
    assert "unknown_future_gate" in exc.value.message
    assert client.items == []


@pytest.mark.asyncio
async def test_advisory_warnings_recorded_in_dry_run_result(tmp_path):
    """Advisory gate failures should be recorded as warnings in dry-run result."""
    run_id = "LP-42-20260529010101"
    advisory_failed_package = good_operational_package()
    advisory_failed_package["gates"]["profit"] = False
    advisory_failed_package["gates"]["market_demand"] = False

    write_package(tmp_path, run_id, good_payload(), good_report())
    (tmp_path / run_id / "operational_package.json").write_text(
        json.dumps(advisory_failed_package, ensure_ascii=False), encoding="utf-8"
    )
    client = FakeOzonClient()

    result = await guarded_submit_preflight(run_id, tmp_path, mode="dry_run", client=client)

    assert result["success"] is True
    assert set(result["advisory_gate_failures"]) == {"profit", "market_demand"}
    warning_gates = {w["gate"] for w in result["advisory_warnings"]}
    assert warning_gates == {"profit", "market_demand"}
    for warning in result["advisory_warnings"]:
        assert "warning" in warning["message"].lower()


@pytest.mark.asyncio
async def test_confirmation_token_logic_unchanged_with_advisory_gates(tmp_path):
    """Real submit should still require exact confirmation token with advisory gate failures."""
    run_id = "LP-42-20260529010101"
    advisory_failed_package = good_operational_package()
    advisory_failed_package["gates"]["profit"] = False

    write_package(tmp_path, run_id, good_payload(), good_report())
    (tmp_path / run_id / "operational_package.json").write_text(
        json.dumps(advisory_failed_package, ensure_ascii=False), encoding="utf-8"
    )
    client = FakeOzonClient()

    # Wrong confirmation should still fail
    with pytest.raises(GuardedSubmitError) as exc:
        await guarded_submit_preflight(run_id, tmp_path, mode="real", confirmation="wrong", client=client)

    assert exc.value.code == "confirmation_required"
    assert client.items == []


@pytest.mark.asyncio
async def test_real_submit_passes_with_advisory_gate_failures_with_confirmation(tmp_path):
    """Real submit with advisory gate failures should pass with correct confirmation."""
    run_id = "LP-42-20260529010101"
    advisory_failed_package = good_operational_package()
    advisory_failed_package["gates"]["profit"] = False
    advisory_failed_package["gates"]["profit_model"] = False

    write_package(tmp_path, run_id, good_payload(), good_report())
    (tmp_path / run_id / "operational_package.json").write_text(
        json.dumps(advisory_failed_package, ensure_ascii=False), encoding="utf-8"
    )
    client = FakeOzonClient()

    result = await guarded_submit_preflight(
        run_id,
        tmp_path,
        mode="real",
        confirmation=f"CREATE_CARD:{run_id}",
        client=client,
    )

    assert result["success"] is True
    assert result["ozon_write_performed"] is True
    assert set(result["advisory_gate_failures"]) == {"profit", "profit_model"}
