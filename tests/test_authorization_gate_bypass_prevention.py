# -*- coding: utf-8 -*-
"""Tests for P3 authorization gate bypass prevention in guarded-submit.

These tests verify that authorization_gate checks cannot be bypassed:
1. guarded-submit mode=real must check authorization_gate in preflight_report
2. publish_allowed=false must block real submit
3. authorization_status=BLOCKED must block real submit
4. confirmation token alone cannot bypass authorization gate
5. IMAGE_QUALITY_GATE_NOT_PASSED must block real submit (A1.3: renamed from IMAGE_HUMAN_REVIEW_REQUIRED)
6. STOCK_OR_WAREHOUSE_NOT_READY must block real submit
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from app.services.guarded_ozon_submit import (
    GuardedSubmitError,
    guarded_submit_preflight,
)


def _canonical_json_hash(obj: dict) -> str:
    canonical = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def write_package_with_authorization_gate(
    base_dir: Path,
    run_id: str,
    payload: dict,
    report: dict,
    authorization_gate: dict,
) -> Path:
    """Write a package with authorization_gate in preflight_report."""
    package_dir = base_dir / run_id
    package_dir.mkdir(parents=True)
    (package_dir / "payload.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    # Add authorization_gate to report
    report["authorization_gate"] = authorization_gate
    (package_dir / "preflight_report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    (package_dir / "operational_package.json").write_text(
        json.dumps(_good_operational_package(), ensure_ascii=False), encoding="utf-8"
    )
    return package_dir


def _good_payload(**overrides) -> dict:
    payload = {
        "offer_id": "PLATFORM-38",
        "name": "Лежанка для кошек мягкая 52 см",
        "description_category_id": 17030819,
        "type_id": 92946497,
        "price": "1490",
        "currency_code": "CNY",
        "vat": "0",
        "depth": 52,
        "width": 52,
        "height": 22,
        "dimension_unit": "cm",
        "weight": 650,
        "weight_unit": "g",
        "images": ["https://example.com/main.jpg"],
        "primary_image": "https://example.com/main.jpg",
        "attributes": [{"id": 85, "values": [{"value": "Нет бренда"}]}],
        "description": "Описание товара на русском языке.",
    }
    payload.update(overrides)
    return payload


def _good_report(**overrides) -> dict:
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
    }
    report.update(overrides)
    return report


def _good_operational_package(**overrides) -> dict:
    package = {
        "package_version": "1.0.0",
        "ready_for_preflight": True,
        "blockers": [],
        "gates": {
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


def _blocked_authorization_gate(**extra_blockers) -> dict:
    """Return a BLOCKED authorization gate with standard blockers."""
    # A1.3: Renamed IMAGE_HUMAN_REVIEW_REQUIRED to IMAGE_QUALITY_GATE_NOT_PASSED
    # B5.2: Renamed REAL_PUBLISH_AUTHORIZATION_REQUIRED to REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED
    blockers = [
        "IMAGE_QUALITY_GATE_NOT_PASSED",
        "STOCK_OR_WAREHOUSE_NOT_READY",
        "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED",
    ]
    blockers.extend(extra_blockers.get("extra_blockers", []))
    return {
        "version": "listing_publish_authorization_gate_v1",
        "read_only": True,
        "product_id": 38,
        "dry_run_ready": True,
        "publish_allowed": False,
        "release_policy_enforced": True,
        "authorization_status": "BLOCKED",
        "ozon_api_allowed": False,
        "would_publish": False,
        "blockers": blockers,
        "real_publish_blockers": blockers.copy(),
        "warehouse_ready": False,
        "stock_ready": False,
        "release_policy_satisfied": False,
        "image_quality_gate_failed": True,  # A1.3: New field
        "image_human_review_required": True,  # Compatibility: maps to image_quality_gate_failed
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
    }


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


class TestAuthorizationGateBypassPrevention:
    """Tests for P3: authorization gate bypass prevention."""

    @pytest.mark.asyncio
    async def test_real_submit_blocked_when_publish_allowed_false(self, tmp_path):
        """Real submit must be blocked when publish_allowed=false."""
        run_id = "LP-38-20260626010101"
        authorization_gate = _blocked_authorization_gate()
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        with pytest.raises(GuardedSubmitError) as exc:
            await guarded_submit_preflight(
                run_id,
                tmp_path,
                mode="real",
                confirmation=f"CREATE_CARD:{run_id}",
                client=client,
            )

        assert exc.value.code == "authorization_gate_blocked"
        assert client.items == []
        assert client.product_list_calls == []

    @pytest.mark.asyncio
    async def test_real_submit_blocked_when_authorization_status_blocked(self, tmp_path):
        """Real submit must be blocked when authorization_status=BLOCKED."""
        run_id = "LP-38-20260626010102"
        authorization_gate = _blocked_authorization_gate()
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        with pytest.raises(GuardedSubmitError) as exc:
            await guarded_submit_preflight(
                run_id,
                tmp_path,
                mode="real",
                confirmation=f"CREATE_CARD:{run_id}",
                client=client,
            )

        assert exc.value.code == "authorization_gate_blocked"
        # Authorization gate blockers should be in the message
        # A1.3: Check for new blocker name
        assert "IMAGE_QUALITY_GATE_NOT_PASSED" in exc.value.message or "blocked" in exc.value.message.lower()
        assert client.items == []

    @pytest.mark.asyncio
    async def test_confirmation_token_cannot_bypass_authorization_gate(self, tmp_path):
        """Correct confirmation token cannot bypass authorization gate."""
        run_id = "LP-38-20260626010103"
        authorization_gate = _blocked_authorization_gate()
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        # Even with correct confirmation, should still be blocked
        with pytest.raises(GuardedSubmitError) as exc:
            await guarded_submit_preflight(
                run_id,
                tmp_path,
                mode="real",
                confirmation=f"CREATE_CARD:{run_id}",  # Correct confirmation
                client=client,
            )

        assert exc.value.code == "authorization_gate_blocked"
        assert client.items == []

    @pytest.mark.asyncio
    async def test_image_quality_gate_not_passed_blocks_real_submit(self, tmp_path):
        """A1.3: IMAGE_QUALITY_GATE_NOT_PASSED must block real submit."""
        run_id = "LP-38-20260626010104"
        authorization_gate = {
            "version": "listing_publish_authorization_gate_v1",
            "read_only": True,
            "product_id": 38,
            "dry_run_ready": True,
            "publish_allowed": False,
            "release_policy_enforced": True,
            "authorization_status": "BLOCKED",
            "ozon_api_allowed": False,
            "would_publish": False,
            "blockers": ["IMAGE_QUALITY_GATE_NOT_PASSED"],
            "real_publish_blockers": ["IMAGE_QUALITY_GATE_NOT_PASSED"],
            "warehouse_ready": True,
            "stock_ready": True,
            "release_policy_satisfied": True,
            "image_quality_gate_failed": True,  # A1.3: New field
            "image_human_review_required": True,  # Compatibility field
            "safety_flags": {
                "ozon_api_allowed": False,
                "would_publish": False,
            },
        }
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        with pytest.raises(GuardedSubmitError) as exc:
            await guarded_submit_preflight(
                run_id,
                tmp_path,
                mode="real",
                confirmation=f"CREATE_CARD:{run_id}",
                client=client,
            )

        assert exc.value.code == "authorization_gate_blocked"
        # A1.3: Check for new blocker name in error message
        assert "IMAGE_QUALITY_GATE_NOT_PASSED" in exc.value.message
        assert client.items == []

    @pytest.mark.asyncio
    async def test_stock_warehouse_not_ready_blocks_real_submit(self, tmp_path):
        """STOCK_OR_WAREHOUSE_NOT_READY must block real submit."""
        run_id = "LP-38-20260626010105"
        authorization_gate = {
            "version": "listing_publish_authorization_gate_v1",
            "read_only": True,
            "product_id": 38,
            "dry_run_ready": True,
            "publish_allowed": False,
            "release_policy_enforced": True,
            "authorization_status": "BLOCKED",
            "ozon_api_allowed": False,
            "would_publish": False,
            "blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            "warehouse_ready": False,
            "stock_ready": False,
            "release_policy_satisfied": True,
            "image_quality_gate_failed": False,  # A1.3: New field
            "image_human_review_required": False,  # Compatibility field
            "safety_flags": {
                "ozon_api_allowed": False,
                "would_publish": False,
            },
        }
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        with pytest.raises(GuardedSubmitError) as exc:
            await guarded_submit_preflight(
                run_id,
                tmp_path,
                mode="real",
                confirmation=f"CREATE_CARD:{run_id}",
                client=client,
            )

        assert exc.value.code == "authorization_gate_blocked"
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in exc.value.message
        assert client.items == []

    @pytest.mark.asyncio
    async def test_real_publish_release_policy_not_satisfied_blocks_real_submit(self, tmp_path):
        """B5.2: REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED must block real submit."""
        run_id = "LP-38-20260626010106"
        authorization_gate = {
            "version": "listing_publish_authorization_gate_v1",
            "read_only": True,
            "product_id": 38,
            "dry_run_ready": True,
            "publish_allowed": False,
            "release_policy_enforced": True,
            "authorization_status": "BLOCKED",
            "ozon_api_allowed": False,
            "would_publish": False,
            "blockers": ["REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED"],
            "real_publish_blockers": ["REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED"],
            "warehouse_ready": True,
            "stock_ready": True,
            "release_policy_satisfied": False,
            "image_quality_gate_failed": False,  # A1.3: New field
            "image_human_review_required": False,  # Compatibility field
            "safety_flags": {
                "ozon_api_allowed": False,
                "would_publish": False,
            },
        }
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        with pytest.raises(GuardedSubmitError) as exc:
            await guarded_submit_preflight(
                run_id,
                tmp_path,
                mode="real",
                confirmation=f"CREATE_CARD:{run_id}",
                client=client,
            )

        assert exc.value.code == "authorization_gate_blocked"
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in exc.value.message
        assert client.items == []

    @pytest.mark.asyncio
    async def test_dry_run_allowed_with_authorization_gate_blocked(self, tmp_path):
        """dry_run mode should still work when authorization_gate is BLOCKED."""
        run_id = "LP-38-20260626010107"
        authorization_gate = _blocked_authorization_gate()
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        # dry_run should succeed
        result = await guarded_submit_preflight(
            run_id,
            tmp_path,
            mode="dry_run",
            client=client,
        )

        assert result["success"] is True
        assert result["mode"] == "dry_run"
        assert result["ozon_write_performed"] is False
        assert client.items == []

    @pytest.mark.asyncio
    async def test_real_submit_allowed_when_authorization_gate_ready(self, tmp_path):
        """Real submit should be allowed when authorization_gate is READY."""
        run_id = "LP-38-20260626010108"
        authorization_gate = {
            "version": "listing_publish_authorization_gate_v1",
            "read_only": True,
            "product_id": 38,
            "dry_run_ready": True,
            "publish_allowed": True,
            "release_policy_enforced": True,
            "authorization_status": "READY",
            "ozon_api_allowed": False,
            "would_publish": False,
            "blockers": [],
            "real_publish_blockers": [],
            "warehouse_ready": True,
            "stock_ready": True,
            "release_policy_satisfied": True,
            "image_quality_gate_failed": False,  # A1.3: New field
            "image_human_review_required": False,  # Compatibility field
            "safety_flags": {
                "ozon_api_allowed": False,
                "would_publish": False,
            },
        }
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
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
        assert result["mode"] == "real"
        assert result["ozon_write_performed"] is True
        assert len(client.items) == 1

    @pytest.mark.asyncio
    async def test_no_ozon_api_call_when_authorization_gate_blocked(self, tmp_path):
        """No Ozon API calls should be made when authorization_gate is BLOCKED."""
        run_id = "LP-38-20260626010109"
        authorization_gate = _blocked_authorization_gate()
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        with pytest.raises(GuardedSubmitError) as exc:
            await guarded_submit_preflight(
                run_id,
                tmp_path,
                mode="real",
                confirmation=f"CREATE_CARD:{run_id}",
                client=client,
            )

        # Verify no Ozon API calls were made
        assert client.items == []
        assert client.product_list_calls == []
        assert exc.value.code == "authorization_gate_blocked"

    @pytest.mark.asyncio
    async def test_all_real_publish_blockers_in_error_message(self, tmp_path):
        """All real_publish_blockers should be included in error message."""
        run_id = "LP-38-20260626010110"
        authorization_gate = _blocked_authorization_gate()
        write_package_with_authorization_gate(
            tmp_path, run_id, _good_payload(), _good_report(), authorization_gate
        )
        client = FakeOzonClient()

        with pytest.raises(GuardedSubmitError) as exc:
            await guarded_submit_preflight(
                run_id,
                tmp_path,
                mode="real",
                confirmation=f"CREATE_CARD:{run_id}",
                client=client,
            )

        message = exc.value.message
        # A1.3: Check for new blocker name in error message
        assert "IMAGE_QUALITY_GATE_NOT_PASSED" in message
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in message
        # B5.2: Check new release policy blocker code
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in message
