# -*- coding: utf-8 -*-
"""Guarded Ozon card creation from a verified local preflight package.

This module is intentionally narrow:
- dry_run performs no Ozon write;
- real mode requires an exact confirmation token;
- stock and warehouse fields are stripped before any product import call;
- prior real submit result is reused to prevent accidental duplicate submits.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.services.ozon_category_metadata import validate_category_type_pair
from app.services.ozon_api import OzonAPIClient

RUN_ID_RE = re.compile(r"^LP-\d+-\d{14}$")
CONFIRMATION_PREFIX = "CREATE_CARD:"
FORBIDDEN_SUBMIT_KEYS = {"stock", "stocks", "warehouse", "warehouse_id"}
DEFAULT_RETRY_DELAYS = (1.0, 2.0, 4.0)
DEFAULT_CIRCUIT_FAILURE_THRESHOLD = 3
DEFAULT_CIRCUIT_COOLDOWN_SECONDS = 300
REQUIRED_LISTING_SAFETY_GATES = {
    "supply",
    "cost",
    "sku_stability",
    "supplier_stability",
    "logistics",
    "attributes",
    "listing_facts",
    "selling_points",
    "keywords",
    "title_quality",
    "content",
    "image_plan",
    "compliance",
}

ADVISORY_MARKET_GATES = {
    "profit",
    "profit_model",
    "blue_ocean",
    "risk_score",
    "market_demand",
    "competition",
    "conversion",
    "ozon_price_band",
    "ozon_search_volume",
    "ozon_competition",
    "ozon_review_risk",
    "market_evidence",
    "market_keyword_alignment",
    "content_keyword_alignment",
}

REQUIRED_OPERATIONAL_GATES = REQUIRED_LISTING_SAFETY_GATES | ADVISORY_MARKET_GATES


class GuardedSubmitError(Exception):
    """Expected guarded submit failure with a stable machine-readable code."""

    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class OzonApiValidationError(Exception):
    """Ozon returned a business or validation error payload, not a transport failure."""

    def __init__(self, report: dict):
        super().__init__(str(report.get("message") or "Ozon API validation failed"))
        self.report = report


class OzonApiTransportResultError(Exception):
    """The Ozon client returned a wrapped transport failure result."""


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_utc_timestamp(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_json_canonical(obj: dict) -> str:
    canonical = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read_file_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError as exc:
        raise GuardedSubmitError("package_not_found", f"Missing preflight file: {path.name}", 404) from exc


def _load_json_file(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise GuardedSubmitError("package_not_found", f"Missing preflight file: {path.name}", 404) from exc
    except json.JSONDecodeError as exc:
        raise GuardedSubmitError("invalid_package_json", f"Invalid JSON in preflight file: {path.name}", 400) from exc
    if not isinstance(data, dict):
        raise GuardedSubmitError("invalid_package_json", f"Preflight file must contain an object: {path.name}", 400)
    return data


def _package_dir(base_dir: Path, run_id: str) -> Path:
    if not RUN_ID_RE.match(run_id):
        raise GuardedSubmitError("invalid_run_id", "Invalid preflight run id", 400)
    return base_dir / run_id


def _strip_forbidden_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_forbidden_keys(child)
            for key, child in value.items()
            if str(key).lower() not in FORBIDDEN_SUBMIT_KEYS
        }
    if isinstance(value, list):
        return [_strip_forbidden_keys(item) for item in value]
    return value


def build_card_create_item(payload: dict) -> dict:
    """Build one Ozon product-import item without stock or warehouse mutation fields."""
    allow_keys = {
        "offer_id",
        "name",
        "description_category_id",
        "type_id",
        "price",
        "currency_code",
        "vat",
        "depth",
        "width",
        "height",
        "dimension_unit",
        "weight",
        "weight_unit",
        "images",
        "primary_image",
        "attributes",
        "description",
    }
    item = {key: copy.deepcopy(payload[key]) for key in allow_keys if key in payload}
    return _strip_forbidden_keys(item)


def _assert_preflight_ready(report: dict) -> None:
    if not report.get("ready_for_high_quality_submit"):
        blockers = report.get("blockers") or ["preflight report is not ready for high quality submit"]
        raise GuardedSubmitError("preflight_not_ready", "; ".join(str(item) for item in blockers), 409)

    gates = report.get("gate_summary") or {}
    failed_gates = [name for name, passed in gates.items() if not passed]
    if failed_gates:
        raise GuardedSubmitError("preflight_gate_failed", f"Failed gates: {', '.join(failed_gates)}", 409)


def _assert_authorization_gate_allows_real_submit(report: dict) -> None:
    """P3: Check authorization_gate before real Ozon submit.

    This function enforces that authorization_gate must allow real publication.
    It must be called BEFORE any Ozon API write operation.

    Even if preflight passed, authorization_gate can still block real submit due to:
    - IMAGE_HUMAN_REVIEW_REQUIRED
    - STOCK_OR_WAREHOUSE_NOT_READY
    - REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED
    - Other real_publish_blockers

    B5.2: Comment updated to reflect release policy semantics
    (REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED replaces REAL_PUBLISH_AUTHORIZATION_REQUIRED).
    """
    authorization_gate = report.get("authorization_gate")
    if not authorization_gate:
        # No authorization_gate in report - this is a safety violation
        # All preflight reports must have authorization_gate since P2
        raise GuardedSubmitError(
            "authorization_gate_missing",
            "Preflight report must contain authorization_gate. Regenerate preflight package.",
            409,
        )

    publish_allowed = authorization_gate.get("publish_allowed", False)
    authorization_status = authorization_gate.get("authorization_status", "UNKNOWN")
    blockers = authorization_gate.get("real_publish_blockers") or authorization_gate.get("blockers") or []

    if not publish_allowed or authorization_status == "BLOCKED":
        blocker_message = "; ".join(str(b) for b in blockers) if blockers else "authorization_gate blocked"
        raise GuardedSubmitError(
            "authorization_gate_blocked",
            f"Authorization gate blocked real publish: {blocker_message}",
            409,
        )


def _assert_operational_package_ready(package_dir: Path) -> dict:
    package_path = package_dir / "operational_package.json"
    if not package_path.exists():
        raise GuardedSubmitError(
            "operational_package_required",
            "Missing operational_package.json. Run pre-listing optimization before dry-run or real submit.",
            409,
        )

    package = _load_json_file(package_path)
    if not package.get("ready_for_preflight"):
        blockers = package.get("blockers") or ["pre-listing optimization package is not ready"]
        raise GuardedSubmitError(
            "operational_package_not_ready",
            "; ".join(str(item) for item in blockers),
            409,
        )

    gates = package.get("gates") or {}
    all_required_gates = REQUIRED_LISTING_SAFETY_GATES | ADVISORY_MARKET_GATES
    missing_gates = sorted(all_required_gates.difference(gates))
    if missing_gates:
        raise GuardedSubmitError(
            "operational_package_incomplete",
            f"Missing operational gates: {', '.join(missing_gates)}",
            409,
        )

    # Separate gate failures by classification
    listing_safety_failures = sorted(
        name for name in REQUIRED_LISTING_SAFETY_GATES if not gates.get(name)
    )
    advisory_gate_failures = sorted(
        name for name in ADVISORY_MARKET_GATES if not gates.get(name)
    )

    # Unknown gates that are neither safety nor advisory
    unknown_gates = sorted(name for name in gates if name not in all_required_gates)
    unknown_failures = sorted(name for name in unknown_gates if not gates.get(name))

    # Listing safety gates are hard blockers
    if listing_safety_failures:
        raise GuardedSubmitError(
            "operational_package_gate_failed",
            f"Failed listing safety gates: {', '.join(listing_safety_failures)}",
            409,
        )

    # Advisory market gates are warnings only, do not raise
    # Unknown gate failures are treated as hard blockers for safety
    if unknown_failures:
        raise GuardedSubmitError(
            "operational_package_unknown_gate_failed",
            f"Failed unknown gates (treated as blockers for safety): {', '.join(unknown_failures)}",
            409,
        )

    # Return package with advisory failure info attached
    package["listing_safety_gate_failures"] = listing_safety_failures
    package["advisory_gate_failures"] = advisory_gate_failures
    package["unknown_gates"] = unknown_gates
    return package


def _assert_submit_item_ready(item: dict) -> None:
    invalid_fields = []
    parsed_values = {}
    for field in ("description_category_id", "type_id"):
        try:
            value = int(item.get(field) or 0)
        except (TypeError, ValueError):
            value = 0
        parsed_values[field] = value
        if value <= 0:
            invalid_fields.append(field)

    if invalid_fields:
        raise GuardedSubmitError(
            "submit_item_invalid",
            f"Invalid Ozon import fields: {', '.join(invalid_fields)}",
            409,
        )

    validation = validate_category_type_pair(
        parsed_values["description_category_id"],
        parsed_values["type_id"],
    )
    if not (validation.get("valid") and validation.get("verified")):
        error_code = validation.get("error_code") or "category_type_pair_unverified"
        raise GuardedSubmitError(
            "category_type_pair_invalid",
            "Ozon description_category_id/type_id pair is not verified by official category tree: "
            f"{error_code}",
            409,
        )


def _circuit_path(package_dir: Path) -> Path:
    return package_dir / "guarded_submit_circuit.json"


def _assert_circuit_allows_submit(package_dir: Path) -> None:
    circuit_path = _circuit_path(package_dir)
    if not circuit_path.exists():
        return

    circuit = _load_json_file(circuit_path)
    if circuit.get("state") != "open":
        return

    cooldown_until = _parse_utc_timestamp(str(circuit.get("cooldown_until", "")))
    if cooldown_until and datetime.now(UTC) < cooldown_until:
        raise GuardedSubmitError(
            "ozon_circuit_open",
            f"Ozon submit circuit is open until {circuit.get('cooldown_until')}",
            503,
        )


def _clear_circuit(package_dir: Path) -> None:
    circuit_path = _circuit_path(package_dir)
    if circuit_path.exists():
        circuit_path.unlink()


def _record_circuit_failure(
    package_dir: Path,
    exc: Exception,
    failure_threshold: int,
    cooldown_seconds: int,
) -> None:
    circuit_path = _circuit_path(package_dir)
    current = _load_json_file(circuit_path) if circuit_path.exists() else {}
    failure_count = int(current.get("failure_count") or 0) + 1
    now = datetime.now(UTC)
    circuit = {
        "state": "closed",
        "failure_count": failure_count,
        "last_failure_at": _utc_now(),
        "last_error_type": type(exc).__name__,
        "last_error": str(exc),
    }
    if failure_count >= failure_threshold:
        circuit["state"] = "open"
        circuit["opened_at"] = _utc_now()
        circuit["cooldown_until"] = (now + timedelta(seconds=cooldown_seconds)).isoformat(
            timespec="seconds"
        ).replace("+00:00", "Z")
    circuit_path.write_text(json.dumps(circuit, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalize_ozon_error_item(item: Any) -> dict:
    if isinstance(item, dict):
        code = item.get("code") or item.get("error_code") or item.get("name") or "ozon_error"
        field = item.get("field") or item.get("attribute") or item.get("path") or item.get("parameter")
        message = item.get("message") or item.get("error") or item.get("description") or code
        normalized = {
            "code": str(code),
            "message": str(message),
        }
        if field:
            normalized["field"] = str(field)
        if item.get("details") is not None:
            normalized["details"] = item.get("details")
        return normalized

    return {
        "code": "ozon_error",
        "message": str(item),
    }


def _extract_api_errors(result: dict) -> list[dict]:
    errors = result.get("errors")
    if isinstance(errors, list) and errors:
        return [_normalize_ozon_error_item(item) for item in errors]

    error = result.get("error")
    if error:
        return [_normalize_ozon_error_item(error)]

    if result.get("code") and "result" not in result:
        return [
            _normalize_ozon_error_item(
                {
                    "code": result.get("code"),
                    "message": result.get("message") or result.get("details") or result.get("code"),
                    "details": result.get("details"),
                }
            )
        ]

    return []


def _is_transport_error_result(result: dict) -> bool:
    error = str(result.get("error") or "").lower()
    if error in {"network error", "request timeout", "multiple request failures"}:
        return True
    if error == "ozon api returned a non-json response":
        status_code = int(result.get("status_code") or 0)
        return status_code >= 500 or status_code == 0
    return False


def _extract_api_error_message(result: dict) -> str | None:
    errors = _extract_api_errors(result)
    if not errors:
        return None
    return "; ".join(str(item.get("message") or item.get("code")) for item in errors)


def _build_ozon_repair_suggestion(error: dict) -> dict:
    code = str(error.get("code") or "").lower()
    field = str(error.get("field") or "").lower()
    message = str(error.get("message") or "").lower()
    combined = " ".join([code, field, message])

    if "attribute" in combined and ("required" in combined or "missing" in combined):
        return {
            "action": "repair_required_attribute",
            "field": error.get("field"),
            "reason": "Ozon requires this attribute before card creation.",
        }
    if "description_category_id" in combined or "type_id" in combined or "category" in combined:
        return {
            "action": "repair_category_type",
            "field": error.get("field"),
            "reason": "Verify description_category_id/type_id against official Ozon category metadata.",
        }
    if "price" in combined:
        return {
            "action": "repair_price",
            "field": error.get("field"),
            "reason": "Check price currency, numeric format, and configured price band.",
        }
    if "image" in combined or "primary_image" in combined:
        return {
            "action": "repair_images",
            "field": error.get("field"),
            "reason": "Check required image URLs and image compliance before resubmission.",
        }
    if "name" in combined or "title" in combined or "description" in combined:
        return {
            "action": "repair_content",
            "field": error.get("field"),
            "reason": "Check Russian title/description content rules before resubmission.",
        }

    return {
        "action": "manual_operator_review",
        "field": error.get("field"),
        "reason": "Unknown Ozon error shape. Preserve raw payload and inspect before retry.",
    }


def _build_ozon_error_report(result: dict, item: dict, package_dir: Path) -> dict:
    errors = _extract_api_errors(result)
    if not errors:
        errors = [{"code": "ozon_error", "message": "Unknown Ozon API error"}]
    suggestions = [_build_ozon_repair_suggestion(error) for error in errors]
    message = "; ".join(str(error.get("message") or error.get("code")) for error in errors)
    return {
        "success": False,
        "mode": "real",
        "run_id": package_dir.name,
        "offer_id": item.get("offer_id"),
        "error_type": "ozon_api_validation",
        "message": message,
        "manual_confirmation_required": True,
        "retry_confirmation_required": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "no_stock_mutation": True,
        "failed_at": _utc_now(),
        "endpoint": "v3/product/import",
        "ozon_errors": errors,
        "repair_suggestions": suggestions,
        "raw_ozon_response": result,
    }


def _persist_ozon_error_report(report: dict, package_dir: Path) -> None:
    (package_dir / "guarded_submit_error_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _existing_offer_block_report_path(package_dir: Path) -> Path:
    return package_dir / "guarded_submit_existing_offer_block_report.json"


def _extract_product_list_items(result: dict) -> list[dict]:
    raw_items = result.get("items")
    if raw_items is None and isinstance(result.get("result"), dict):
        raw_items = result["result"].get("items")
    if not isinstance(raw_items, list):
        return []
    return [item for item in raw_items if isinstance(item, dict)]


def _item_matches_offer_id(item: dict, offer_id: str) -> bool:
    values = [
        item.get("offer_id"),
        item.get("offerID"),
        item.get("offerId"),
    ]
    return any(str(value) == offer_id for value in values if value is not None)


def _build_existing_offer_block_report(
    run_id: str,
    offer_id: str,
    matched_item: dict,
    raw_response: dict,
) -> dict:
    return {
        "success": False,
        "mode": "real",
        "run_id": run_id,
        "offer_id": offer_id,
        "error_type": "existing_offer_id",
        "message": "Create-only guarded submit blocked because offer_id already exists in Ozon.",
        "manual_confirmation_required": True,
        "retry_confirmation_required": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "no_stock_mutation": True,
        "blocked_at": _utc_now(),
        "endpoint": "v3/product/list",
        "matched_product": {
            "offer_id": matched_item.get("offer_id"),
            "product_id": matched_item.get("product_id"),
            "archived": matched_item.get("archived"),
            "is_archived": matched_item.get("is_archived"),
            "visibility": matched_item.get("visibility"),
        },
        "raw_ozon_response": raw_response,
        "recommended_next_action": (
            "Use a unique offer_id for create-only submit, or design an explicit idempotent update strategy "
            "with separate manual confirmation."
        ),
    }


async def _assert_offer_id_not_existing_for_create_only(
    client: OzonAPIClient,
    item: dict,
    package_dir: Path,
) -> None:
    offer_id = str(item.get("offer_id") or "")
    if not offer_id:
        raise GuardedSubmitError("submit_item_invalid", "Invalid Ozon import fields: offer_id", 409)

    result = await client.get_products(limit=100, visibility="ALL", offer_ids=[offer_id])
    if _is_transport_error_result(result):
        report = {
            "success": False,
            "mode": "real",
            "run_id": package_dir.name,
            "offer_id": offer_id,
            "error_type": "offer_id_lookup_transport_failed",
            "message": "Create-only guarded submit blocked because offer_id uniqueness could not be verified.",
            "manual_confirmation_required": True,
            "retry_confirmation_required": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "no_stock_mutation": True,
            "blocked_at": _utc_now(),
            "endpoint": "v3/product/list",
            "raw_ozon_response": result,
            "recommended_next_action": "Repair Ozon read-only connectivity, then rerun the create-only uniqueness check.",
        }
        _existing_offer_block_report_path(package_dir).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        raise GuardedSubmitError("offer_id_lookup_failed", report["message"], 503)

    matches = [product for product in _extract_product_list_items(result) if _item_matches_offer_id(product, offer_id)]
    if not matches:
        return

    report = _build_existing_offer_block_report(package_dir.name, offer_id, matches[0], result)
    _existing_offer_block_report_path(package_dir).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    raise GuardedSubmitError(
        "offer_id_already_exists",
        f"Create-only guarded submit blocked because offer_id already exists: {offer_id}",
        409,
    )


async def _create_product_with_retry(
    client: OzonAPIClient,
    item: dict,
    package_dir: Path,
    retry_delays: tuple[float, ...],
    circuit_failure_threshold: int,
    circuit_cooldown_seconds: int,
) -> tuple[dict, int]:
    attempts = len(retry_delays) + 1
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            result = await client.create_product([item])
            if _is_transport_error_result(result):
                detail = result.get("details") or result.get("body_preview") or result.get("error")
                raise OzonApiTransportResultError(str(detail))
            if _extract_api_errors(result):
                report = _build_ozon_error_report(result, item, package_dir)
                _persist_ozon_error_report(report, package_dir)
                raise OzonApiValidationError(report)
            _clear_circuit(package_dir)
            return result, attempt
        except OzonApiValidationError as exc:
            raise GuardedSubmitError(
                "ozon_api_validation_failed",
                str(exc),
                409,
            ) from exc
        except Exception as exc:
            last_exc = exc
            if attempt == attempts:
                break
            await asyncio.sleep(retry_delays[attempt - 1])

    assert last_exc is not None
    _record_circuit_failure(
        package_dir,
        last_exc,
        circuit_failure_threshold,
        circuit_cooldown_seconds,
    )
    raise GuardedSubmitError("ozon_submit_failed", f"Ozon submit failed: {type(last_exc).__name__}", 502) from last_exc


async def guarded_submit_preflight(
    run_id: str,
    base_dir: Path,
    mode: str = "dry_run",
    confirmation: str = "",
    client: OzonAPIClient | None = None,
    retry_delays: tuple[float, ...] = DEFAULT_RETRY_DELAYS,
    circuit_failure_threshold: int = DEFAULT_CIRCUIT_FAILURE_THRESHOLD,
    circuit_cooldown_seconds: int = DEFAULT_CIRCUIT_COOLDOWN_SECONDS,
) -> dict:
    """Submit a verified preflight package through a guarded Ozon create-card path."""
    if mode not in {"dry_run", "real"}:
        raise GuardedSubmitError("invalid_mode", "mode must be dry_run or real", 400)

    package_dir = _package_dir(base_dir, run_id)
    payload = _load_json_file(package_dir / "payload.json")
    report = _load_json_file(package_dir / "preflight_report.json")
    item = build_card_create_item(payload)

    operational_package = _assert_operational_package_ready(package_dir)
    advisory_gate_failures = operational_package.get("advisory_gate_failures", [])
    _assert_preflight_ready(report)
    _assert_submit_item_ready(item)

    # P3: Check authorization gate for real Ozon submit
    # dry_run mode should bypass the authorization gate check for read-only preview
    # but real mode must enforce it before any Ozon API write

    payload_bytes = (package_dir / "payload.json").read_bytes()
    report_bytes = (package_dir / "preflight_report.json").read_bytes()
    payload_sha256 = _sha256_bytes(payload_bytes)
    preflight_report_sha256 = _sha256_bytes(report_bytes)
    submit_item_sha256 = _sha256_json_canonical(item)

    # Build advisory warnings for advisory gate failures
    advisory_warnings = [
        {"gate": gate, "message": f"Advisory market gate '{gate}' did not pass. This is a warning, not a blocker."}
        for gate in advisory_gate_failures
    ]

    if mode == "dry_run":
        result = {
            "success": True,
            "mode": "dry_run",
            "run_id": run_id,
            "offer_id": item.get("offer_id"),
            "score": report.get("score"),
            "quality_level": report.get("quality_level"),
            "listing_safety_gate_failures": operational_package.get("listing_safety_gate_failures", []),
            "advisory_gate_failures": advisory_gate_failures,
            "advisory_warnings": advisory_warnings,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "no_stock_mutation": True,
            "message": "Guarded submit dry-run recorded locally. No Ozon API write was performed.",
            "checked_at": _utc_now(),
            "payload_sha256": payload_sha256,
            "preflight_report_sha256": preflight_report_sha256,
            "submit_item_sha256": submit_item_sha256,
        }
        (package_dir / "guarded_submit_dry_run.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return result

    expected_confirmation = f"{CONFIRMATION_PREFIX}{run_id}"
    if confirmation != expected_confirmation:
        raise GuardedSubmitError(
            "confirmation_required",
            f"Real submit requires exact confirmation token: {expected_confirmation}",
            409,
        )

    # P3: Check authorization gate BEFORE any Ozon API write
    # This is the critical safety check that cannot be bypassed
    _assert_authorization_gate_allows_real_submit(report)

    result_path = package_dir / "guarded_submit_result.json"
    if result_path.exists():
        existing = _load_json_file(result_path)
        # Verify content consistency before returning idempotent result
        existing_payload_sha256 = existing.get("payload_sha256")
        existing_preflight_sha256 = existing.get("preflight_report_sha256")
        existing_submit_sha256 = existing.get("submit_item_sha256")
        hashes_match = (
            existing_payload_sha256 == payload_sha256
            and existing_preflight_sha256 == preflight_report_sha256
            and existing_submit_sha256 == submit_item_sha256
        )
        if hashes_match:
            existing["idempotent"] = True
            existing["ozon_write_performed"] = False
            existing["hash_verified"] = True
            return existing
        # Hashes mismatch - package was modified after initial submit
        # Log warning but still return existing result with flag
        existing["idempotent"] = True
        existing["ozon_write_performed"] = False
        existing["hash_verified"] = False
        existing["hash_mismatch_detail"] = {
            "payload_sha256": {"stored": existing_payload_sha256, "current": payload_sha256},
            "preflight_report_sha256": {"stored": existing_preflight_sha256, "current": preflight_report_sha256},
            "submit_item_sha256": {"stored": existing_submit_sha256, "current": submit_item_sha256},
        }
        return existing

    ozon_client = client or OzonAPIClient()
    if not ozon_client.is_configured():
        raise GuardedSubmitError("ozon_not_configured", "Ozon API is not configured", 400)

    _assert_circuit_allows_submit(package_dir)
    await _assert_offer_id_not_existing_for_create_only(ozon_client, item, package_dir)
    api_result, retry_attempts = await _create_product_with_retry(
        ozon_client,
        item,
        package_dir,
        retry_delays,
        circuit_failure_threshold,
        circuit_cooldown_seconds,
    )
    result = {
        "success": True,
        "mode": "real",
        "run_id": run_id,
        "offer_id": item.get("offer_id"),
        "score": report.get("score"),
        "quality_level": report.get("quality_level"),
        "listing_safety_gate_failures": operational_package.get("listing_safety_gate_failures", []),
        "advisory_gate_failures": advisory_gate_failures,
        "advisory_warnings": advisory_warnings,
        "ozon_write_performed": True,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "no_stock_mutation": True,
        "endpoint": "v3/product/import",
        "submitted_at": _utc_now(),
        "api_result": api_result,
        "retry_attempts": retry_attempts,
        "idempotent": False,
        "payload_sha256": payload_sha256,
        "preflight_report_sha256": preflight_report_sha256,
        "submit_item_sha256": submit_item_sha256,
    }
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def load_guarded_submit_status(run_id: str, base_dir: Path) -> dict:
    """Load the status of a guarded submit package without calling Ozon API.

    Returns package existence, parsed dry_run/real_result files if present,
    and current audit fingerprints computed from the package's current files.
    Never calls Ozon API.
    """
    package_dir = _package_dir(base_dir, run_id)
    if not package_dir.exists():
        raise GuardedSubmitError("package_not_found", f"Package not found: {run_id}", 404)

    payload_path = package_dir / "payload.json"
    report_path = package_dir / "preflight_report.json"

    # Compute current audit fingerprints from current package files
    payload_bytes = _read_file_bytes(payload_path)
    report_bytes = _read_file_bytes(report_path)
    payload_sha256 = _sha256_bytes(payload_bytes)
    preflight_report_sha256 = _sha256_bytes(report_bytes)
    payload_data = _load_json_file(payload_path)
    submit_item_sha256 = _sha256_json_canonical(build_card_create_item(payload_data))

    current_audit = {
        "payload_sha256": payload_sha256,
        "preflight_report_sha256": preflight_report_sha256,
        "submit_item_sha256": submit_item_sha256,
    }

    dry_run_path = package_dir / "guarded_submit_dry_run.json"
    real_result_path = package_dir / "guarded_submit_result.json"

    status = {
        "success": True,
        "run_id": run_id,
        "package_exists": True,
        "dry_run_file_exists": dry_run_path.exists(),
        "real_result_file_exists": real_result_path.exists(),
        "dry_run": None,
        "real_result": None,
        "current_audit": current_audit,
        "dry_run_matches_current_package": None,
        "real_result_matches_current_package": None,
    }

    if dry_run_path.exists():
        dry_run_data = _load_json_file(dry_run_path)
        status["dry_run"] = dry_run_data
        # Compare all three hashes
        status["dry_run_matches_current_package"] = (
            dry_run_data.get("payload_sha256") == current_audit["payload_sha256"]
            and dry_run_data.get("preflight_report_sha256") == current_audit["preflight_report_sha256"]
            and dry_run_data.get("submit_item_sha256") == current_audit["submit_item_sha256"]
        )

    if real_result_path.exists():
        real_result_data = _load_json_file(real_result_path)
        status["real_result"] = real_result_data
        # Compare all three hashes
        status["real_result_matches_current_package"] = (
            real_result_data.get("payload_sha256") == current_audit["payload_sha256"]
            and real_result_data.get("preflight_report_sha256") == current_audit["preflight_report_sha256"]
            and real_result_data.get("submit_item_sha256") == current_audit["submit_item_sha256"]
        )

    return status
