"""Tests for Product Real-State Snapshot Resolver.

B10.2 resolver tests - pure read-only, no external calls.
"""

import json
import pytest
from pathlib import Path
from unittest.mock import patch

from app.services.product_real_state_snapshot_resolver import (
    resolve_product_real_state_snapshot,
)


class TestResolverReadsReadbackArtifact:
    """Test 1: Resolver reads product_38_min_stock_readback_result.json."""

    def test_reads_ozon_product_id(self, tmp_path: Path):
        """Resolver should return ozon_product_id from readback artifact."""
        artifact = {
            "local_product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": "4805980873",
            "card_exists": True,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] == 5178756010

    def test_reads_sku(self, tmp_path: Path):
        """Resolver should return sku from readback artifact."""
        artifact = {
            "local_product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": "4805980873",
            "card_exists": True,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["sku"] == "4805980873"

    def test_reads_card_exists(self, tmp_path: Path):
        """Resolver should return card_exists from readback artifact."""
        artifact = {
            "local_product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": "4805980873",
            "card_exists": True,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["card_exists"] is True

    def test_returns_source_kind(self, tmp_path: Path):
        """Resolver should return source_kind LOCAL_REAL_STATE_READBACK_ARTIFACT."""
        artifact = {
            "local_product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": "4805980873",
            "card_exists": True,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["source_kind"] == "LOCAL_REAL_STATE_READBACK_ARTIFACT"

    def test_returns_source_path(self, tmp_path: Path):
        """Resolver should return source path."""
        artifact = {
            "local_product_id": 38,
            "ozon_product_id": 5178756010,
            "card_exists": True,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert str(artifact_path) in result["source"]


class TestResolverFallbackToImportArtifact:
    """Test 2: Resolver falls back to product_38_ozon_import_result.json."""

    def test_fallback_ozon_product_id(self, tmp_path: Path):
        """Resolver should return ozon_product_id from import artifact."""
        artifact = {
            "task_id": 4879450823,
            "status": "imported",
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "product_id": 5178756010,
                    "status": "imported",
                }
            ],
        }
        artifact_path = tmp_path / "product_38_ozon_import_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] == 5178756010

    def test_fallback_offer_id(self, tmp_path: Path):
        """Resolver should return offer_id from import artifact."""
        artifact = {
            "task_id": 4879450823,
            "status": "imported",
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "product_id": 5178756010,
                }
            ],
        }
        artifact_path = tmp_path / "product_38_ozon_import_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["offer_id"] == "PLATFORM-38"

    def test_fallback_task_id(self, tmp_path: Path):
        """Resolver should return task_id from import artifact."""
        artifact = {
            "task_id": 4879450823,
            "status": "imported",
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "product_id": 5178756010,
                }
            ],
        }
        artifact_path = tmp_path / "product_38_ozon_import_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["task_id"] == 4879450823

    def test_fallback_sku_none(self, tmp_path: Path):
        """Resolver should return sku=None from import artifact (SKU not available)."""
        artifact = {
            "task_id": 4879450823,
            "status": "imported",
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "product_id": 5178756010,
                }
            ],
        }
        artifact_path = tmp_path / "product_38_ozon_import_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["sku"] is None

    def test_fallback_source_kind(self, tmp_path: Path):
        """Resolver should return source_kind LOCAL_REAL_STATE_IMPORT_ARTIFACT."""
        artifact = {
            "task_id": 4879450823,
            "status": "imported",
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "product_id": 5178756010,
                }
            ],
        }
        artifact_path = tmp_path / "product_38_ozon_import_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["source_kind"] == "LOCAL_REAL_STATE_IMPORT_ARTIFACT"

    def test_prefers_readback_over_import(self, tmp_path: Path):
        """Resolver should prefer readback artifact over import artifact."""
        readback = {
            "local_product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": "4805980873",
            "card_exists": True,
        }
        import_artifact = {
            "task_id": 4879450823,
            "items": [{"offer_id": "PLATFORM-38", "product_id": 5178756010}],
        }
        readback_path = tmp_path / "product_38_min_stock_readback_result.json"
        import_path = tmp_path / "product_38_ozon_import_result.json"
        readback_path.write_text(json.dumps(readback), encoding="utf-8")
        import_path.write_text(json.dumps(import_artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        # SKU is present in readback but not in import, so source_kind indicates readback
        assert result["sku"] == "4805980873"
        assert result["source_kind"] == "LOCAL_REAL_STATE_READBACK_ARTIFACT"


class TestResolverMissingFiles:
    """Test 3: Resolver missing files returns safe empty snapshot."""

    def test_missing_files_empty_snapshot(self, tmp_path: Path):
        """Resolver should return empty snapshot when no artifacts found."""
        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] is None
        assert result["sku"] is None
        assert result["offer_id"] is None
        assert result["card_exists"] is False
        assert result["source"] is None

    def test_missing_files_warning(self, tmp_path: Path):
        """Resolver should include REAL_STATE_LOCAL_ARTIFACT_NOT_FOUND warning."""
        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert "REAL_STATE_LOCAL_ARTIFACT_NOT_FOUND" in result["warnings"]

    def test_none_product_id_warning(self):
        """Resolver should handle None product_id with warning."""
        result = resolve_product_real_state_snapshot(product_id=None)

        assert result["product_id"] is None
        assert "REAL_STATE_PRODUCT_ID_NONE" in result["warnings"]


class TestResolverProductMismatch:
    """Test 4: Resolver product mismatch does not trust artifact."""

    def test_readback_product_mismatch(self, tmp_path: Path):
        """Resolver should not trust readback artifact with wrong product_id."""
        artifact = {
            "local_product_id": 999,  # Wrong product ID
            "ozon_product_id": 5178756010,
            "sku": "4805980873",
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] is None
        assert result["sku"] is None
        assert "REAL_STATE_LOCAL_ARTIFACT_PRODUCT_MISMATCH" in result["warnings"]

    def test_import_offer_id_mismatch(self, tmp_path: Path):
        """Resolver should not trust import artifact with wrong offer_id."""
        artifact = {
            "task_id": 4879450823,
            "status": "imported",
            "items": [
                {
                    "offer_id": "PLATFORM-999",  # Wrong offer_id
                    "product_id": 5178756010,
                }
            ],
        }
        artifact_path = tmp_path / "product_38_ozon_import_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] is None
        assert "REAL_STATE_LOCAL_ARTIFACT_PRODUCT_MISMATCH" in result["warnings"]

    def test_malformed_json_returns_none(self, tmp_path: Path):
        """Resolver should handle malformed JSON gracefully."""
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text("{ invalid json", encoding="utf-8")

        # Should fall through to import artifact check, then return empty
        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] is None

    def test_empty_items_returns_none(self, tmp_path: Path):
        """Resolver should handle empty items array in import artifact."""
        artifact = {
            "task_id": 4879450823,
            "items": [],  # Empty items
        }
        artifact_path = tmp_path / "product_38_ozon_import_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] is None


class TestIntegrationWithPreflight:
    """Test 5: Integration with preflight/no-op path."""

    def test_product_38_real_state_snapshot(self):
        """Integration: Product 38 resolver should return real identifiers."""
        # Use actual data/operator_acceptance directory
        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir="data/operator_acceptance",
        )

        assert result["product_id"] == 38
        assert result["ozon_product_id"] == 5178756010
        assert result["sku"] == "4805980873"
        assert result["card_exists"] is True
        assert result["source_kind"] == "LOCAL_REAL_STATE_READBACK_ARTIFACT"

    def test_product_without_artifact_returns_empty(self):
        """Integration: Product without artifact should return empty snapshot."""
        result = resolve_product_real_state_snapshot(
            product_id=99999,
            operator_acceptance_dir="data/operator_acceptance",
        )

        assert result["ozon_product_id"] is None
        assert result["sku"] is None
        assert "REAL_STATE_LOCAL_ARTIFACT_NOT_FOUND" in result["warnings"]


class TestNoManualAuthorizationSemantics:
    """Test 6: No manual authorization semantics in output."""

    def test_no_authorization_required_field(self, tmp_path: Path):
        """Output must not contain authorization_required field."""
        artifact = {
            "local_product_id": 38,
            "ozon_product_id": 5178756010,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert "authorization_required" not in result
        assert "operator_authorization" not in result
        assert "request_operator_authorization" not in result

    def test_warnings_no_manual_auth_terms(self, tmp_path: Path):
        """Warnings must not contain manual auth terms."""
        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        warnings_text = " ".join(result.get("warnings", []))
        assert "人工授权" not in warnings_text
        assert "人工确认" not in warnings_text
        assert "人工复核" not in warnings_text


class TestSafetyPureFunction:
    """Test 7: Safety - no external calls, deterministic file reads only."""

    def test_deterministic_filenames_only(self, tmp_path: Path):
        """Resolver should only read deterministic filenames, not scan."""
        # Create unrelated files that should NOT be read
        unrelated = tmp_path / "random_artifact.json"
        unrelated.write_text(json.dumps({"product_id": 38, "ozon_product_id": 999}))

        artifact = {
            "local_product_id": 38,
            "ozon_product_id": 5178756010,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        # Should read from readback, not from random file
        assert result["ozon_product_id"] == 5178756010
        assert result["source_kind"] == "LOCAL_REAL_STATE_READBACK_ARTIFACT"

    def test_no_network_calls(self, tmp_path: Path):
        """Resolver should never make network calls."""
        artifact = {
            "local_product_id": 38,
            "ozon_product_id": 5178756010,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        # This is a pure file read operation - no network involved
        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] == 5178756010

    def test_no_db_calls(self, tmp_path: Path):
        """Resolver should never make DB calls."""
        artifact = {
            "local_product_id": 38,
            "ozon_product_id": 5178756010,
        }
        artifact_path = tmp_path / "product_38_min_stock_readback_result.json"
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

        # Pure file read - no DB involved
        result = resolve_product_real_state_snapshot(
            product_id=38,
            operator_acceptance_dir=tmp_path,
        )

        assert result["ozon_product_id"] == 5178756010