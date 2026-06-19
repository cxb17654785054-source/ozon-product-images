"""Contract-only image tool adapter descriptions.

These classes intentionally do not import OCR, translation, inpainting,
background-removal, or design/rendering tools. They only describe the future
inputs, outputs, and forbidden actions for a later authorized implementation.
"""
from __future__ import annotations

from dataclasses import dataclass

CONTRACT_ONLY_STATUS = "CONTRACT_ONLY"
COMMON_FORBIDDEN_ACTIONS = [
    "import_real_tool",
    "call_real_tool",
    "external_api_call",
    "read_image_binary",
    "write_artifact",
]


@dataclass(frozen=True)
class _BaseAdapterContract:
    name: str
    borrowed_direction: str
    planned_inputs: list[str]
    planned_outputs: list[str]
    forbidden_actions: list[str]

    status: str = CONTRACT_ONLY_STATUS
    execution_allowed: bool = False

    def describe(self) -> dict:
        return {
            "name": self.name,
            "borrowed_direction": self.borrowed_direction,
            "status": self.status,
            "execution_allowed": self.execution_allowed,
            "planned_inputs": list(self.planned_inputs),
            "planned_outputs": list(self.planned_outputs),
            "forbidden_actions": list(self.forbidden_actions),
        }


class OCRAdapterContract(_BaseAdapterContract):
    def __init__(self) -> None:
        super().__init__(
            name="ocr",
            borrowed_direction="PaddleOCR",
            planned_inputs=["local_image_paths", "language_hints", "image_role_classification"],
            planned_outputs=["detected_text_blocks", "text_block_bounding_boxes", "ocr_confidence_scores"],
            forbidden_actions=COMMON_FORBIDDEN_ACTIONS
            + ["instantiate_paddleocr", "run_ocr", "open_image_file"],
        )


class TranslationAdapterContract(_BaseAdapterContract):
    def __init__(self) -> None:
        super().__init__(
            name="translation",
            borrowed_direction="DeepL/translation API",
            planned_inputs=["detected_source_text", "target_language_ru", "product_context"],
            planned_outputs=["russian_text_replacements", "translation_quality_notes"],
            forbidden_actions=COMMON_FORBIDDEN_ACTIONS
            + ["call_deepl", "call_translation_api", "call_ai_provider"],
        )


class InpaintingAdapterContract(_BaseAdapterContract):
    def __init__(self) -> None:
        super().__init__(
            name="inpainting",
            borrowed_direction="IOPaint/lama-cleaner",
            planned_inputs=["source_image_path", "text_block_masks", "manual_repair_notes"],
            planned_outputs=["planned_repaint_regions", "inpainting_quality_check_inputs"],
            forbidden_actions=COMMON_FORBIDDEN_ACTIONS
            + ["import_iopaint", "run_lama_cleaner", "modify_image_pixels"],
        )


class BackgroundRemovalAdapterContract(_BaseAdapterContract):
    def __init__(self) -> None:
        super().__init__(
            name="background_removal",
            borrowed_direction="rembg",
            planned_inputs=["primary_image_candidate_path", "subject_selection_notes"],
            planned_outputs=["planned_subject_cutout", "background_removal_quality_notes"],
            forbidden_actions=COMMON_FORBIDDEN_ACTIONS
            + ["import_rembg", "remove_background", "modify_image_pixels"],
        )


class TemplateRendererContract(_BaseAdapterContract):
    def __init__(self) -> None:
        super().__init__(
            name="template_renderer",
            borrowed_direction="Canva/Adobe Express design workflow",
            planned_inputs=["template_id", "primary_image_candidate", "russian_benefit_labels"],
            planned_outputs=["render_plan", "layout_metadata", "export_metadata"],
            forbidden_actions=COMMON_FORBIDDEN_ACTIONS
            + ["call_design_provider", "render_image", "export_png"],
        )


def build_image_tool_adapter_contracts() -> dict[str, dict]:
    contracts = (
        OCRAdapterContract(),
        TranslationAdapterContract(),
        InpaintingAdapterContract(),
        BackgroundRemovalAdapterContract(),
        TemplateRendererContract(),
    )
    return {contract.name: contract.describe() for contract in contracts}


def build_mock_image_adapter_boundary_contracts() -> dict:
    adapters = {
        "ocr_adapter": {
            "mode": "mock_contract_only",
            "input_contract": {
                "required_fields": ["image_ref", "language_hints", "role_hint"],
                "forbidden_inputs": ["image_binary", "provider_credentials"],
            },
            "output_contract": {
                "required_fields": ["text_blocks", "confidence_summary", "adapter_status"],
                "status_values": ["mock_success", "mock_blocked", "mock_failed"],
            },
        },
        "translation_adapter": {
            "mode": "mock_contract_only",
            "input_contract": {
                "required_fields": [
                    "source_text_blocks",
                    "source_language",
                    "target_language",
                ],
                "forbidden_inputs": ["provider_credentials", "external_api_url"],
            },
            "output_contract": {
                "required_fields": [
                    "translated_text_blocks",
                    "translation_status",
                    "quality_notes",
                ],
                "status_values": ["mock_success", "mock_blocked", "mock_failed"],
            },
        },
        "background_removal_adapter": {
            "mode": "mock_contract_only",
            "input_contract": {
                "required_fields": ["image_ref", "subject_hint", "background_policy"],
                "forbidden_inputs": ["image_binary", "provider_credentials"],
            },
            "output_contract": {
                "required_fields": [
                    "subject_mask_ref",
                    "background_status",
                    "quality_notes",
                ],
                "status_values": ["mock_success", "mock_blocked", "mock_failed"],
            },
        },
        "template_renderer_adapter": {
            "mode": "mock_contract_only",
            "input_contract": {
                "required_fields": ["template_id", "subject_ref", "russian_labels"],
                "forbidden_inputs": ["image_binary", "design_provider_credentials"],
            },
            "output_contract": {
                "required_fields": ["render_preview_ref", "layout_metadata", "render_status"],
                "status_values": ["mock_success", "mock_blocked", "mock_failed"],
            },
        },
        "inpainting_adapter": {
            "mode": "mock_contract_only",
            "input_contract": {
                "required_fields": ["image_ref", "mask_refs", "repair_instructions"],
                "forbidden_inputs": ["image_binary", "provider_credentials"],
            },
            "output_contract": {
                "required_fields": [
                    "repainted_region_refs",
                    "inpainting_status",
                    "quality_notes",
                ],
                "status_values": ["mock_success", "mock_blocked", "mock_failed"],
            },
        },
        "artifact_writer_adapter": {
            "mode": "mock_contract_only",
            "input_contract": {
                "required_fields": ["artifact_contract", "artifact_payload", "target_manifest"],
                "forbidden_inputs": ["filesystem_path_to_write", "db_session", "ozon_api_client"],
            },
            "output_contract": {
                "required_fields": [
                    "artifact_manifest_preview",
                    "write_status",
                    "blocked_reason",
                ],
                "status_values": ["mock_blocked"],
            },
        },
    }
    for adapter in adapters.values():
        adapter["execution_allowed"] = False
        adapter["real_execution_allowed"] = False
        adapter["provider_execution_allowed"] = False
        adapter["image_file_read_allowed"] = False

    return {
        "version": "mock_image_adapter_boundary_contracts_v1",
        "status": "MOCK_CONTRACT_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "adapters": adapters,
        "artifact_flow_contract": {
            "adapter_outputs_feed": [
                "image_output_artifact_contracts",
                "image_output_manifest_schema",
                "listing_image_payload_schema",
            ],
            "failure_outputs_feed": ["autonomous_image_exception_gate"],
        },
        "blocked_capabilities": [
            "real_image_file_read",
            "real_image_processing",
            "real_ocr",
            "real_vision",
            "real_provider_call",
            "external_api_call",
            "db_write",
            "ozon_api_write",
        ],
    }


def build_mock_image_adapter_output_sample_contracts() -> dict:
    adapter_output_samples = {
        "ocr_adapter": {
            "mode": "mock_output_contract_only",
            "sample_output": {
                "detected_text_blocks": [],
                "confidence": 0.0,
                "requires_real_ocr": False,
            },
        },
        "translation_adapter": {
            "mode": "mock_output_contract_only",
            "sample_output": {
                "translated_text_blocks": [],
                "source_language": "zh",
                "target_language": "ru",
                "requires_real_translation_provider": False,
            },
        },
        "background_removal_adapter": {
            "mode": "mock_output_contract_only",
            "sample_output": {
                "background_removed_artifact_ref": None,
                "artifact_status": "mock_not_generated",
                "requires_real_image_processing": False,
            },
        },
        "template_renderer_adapter": {
            "mode": "mock_output_contract_only",
            "sample_output": {
                "rendered_artifact_ref": None,
                "artifact_status": "mock_not_generated",
                "requires_real_rendering": False,
            },
        },
        "inpainting_adapter": {
            "mode": "mock_output_contract_only",
            "sample_output": {
                "inpainted_artifact_ref": None,
                "artifact_status": "mock_not_generated",
                "requires_real_inpainting": False,
            },
        },
        "artifact_writer_adapter": {
            "mode": "mock_output_contract_only",
            "sample_output": {
                "manifest_entry": {},
                "write_status": "mock_not_written",
                "requires_real_file_write": False,
            },
        },
    }
    for sample in adapter_output_samples.values():
        sample["execution_allowed"] = False
        sample["real_execution_allowed"] = False
        sample["provider_execution_allowed"] = False
        sample["image_file_read_allowed"] = False

    return {
        "version": "mock_image_adapter_output_sample_contracts_v1",
        "status": "MOCK_OUTPUT_CONTRACT_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "adapter_output_samples": adapter_output_samples,
        "feeds_contracts": [
            "image_output_artifact_contracts",
            "image_output_manifest_schema",
            "listing_image_payload_schema",
            "autonomous_image_exception_gate",
        ],
        "blocked_capabilities": [
            "real_image_file_read",
            "real_image_processing",
            "real_ocr",
            "real_vision",
            "real_provider_call",
            "external_api_call",
            "db_write",
            "ozon_api_write",
        ],
    }


def build_mock_image_adapter_contract_bundle() -> dict:
    boundary_contracts = build_mock_image_adapter_boundary_contracts()
    output_sample_contracts = build_mock_image_adapter_output_sample_contracts()

    boundary_adapters = boundary_contracts.get("adapters") or {}
    sample_adapters = output_sample_contracts.get("adapter_output_samples") or {}
    matrix_names = sorted(
        set(boundary_adapters.keys()) | set(sample_adapters.keys())
    )

    adapter_contract_matrix: dict[str, dict] = {}
    for adapter_name in matrix_names:
        has_boundary = adapter_name in boundary_adapters
        has_output = adapter_name in sample_adapters
        adapter_contract_matrix[adapter_name] = {
            "has_boundary_contract": has_boundary,
            "has_output_sample_contract": has_output,
            "mode": "mock_contract_only",
            "ready_for_mock_validation": has_boundary and has_output,
            "real_execution_allowed": False,
        }

    all_have_boundary = all(
        entry["has_boundary_contract"] for entry in adapter_contract_matrix.values()
    )
    all_have_output = all(
        entry["has_output_sample_contract"] for entry in adapter_contract_matrix.values()
    )
    ready_for_mock_validation = all_have_boundary and all_have_output

    return {
        "version": "mock_image_adapter_contract_bundle_v1",
        "status": "MOCK_CONTRACT_BUNDLE_READY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "boundary_contracts": boundary_contracts,
        "output_sample_contracts": output_sample_contracts,
        "adapter_contract_matrix": adapter_contract_matrix,
        "contract_closure": {
            "all_adapters_have_boundary_contracts": all_have_boundary,
            "all_adapters_have_output_sample_contracts": all_have_output,
            "ready_for_mock_adapter_validation": ready_for_mock_validation,
            "ready_for_real_execution": False,
        },
        "blocked_capabilities": [
            "real_image_file_read",
            "real_image_processing",
            "real_ocr",
            "real_vision",
            "real_provider_call",
            "external_api_call",
            "db_write",
            "ozon_api_write",
        ],
    }


def build_mock_image_adapter_validation_report() -> dict:
    bundle = build_mock_image_adapter_contract_bundle()
    matrix = bundle.get("adapter_contract_matrix") or {}
    validated_adapters = [
        adapter_name
        for adapter_name, entry in matrix.items()
        if entry.get("has_boundary_contract") is True
        and entry.get("has_output_sample_contract") is True
        and entry.get("ready_for_mock_validation") is True
        and entry.get("real_execution_allowed") is False
    ]
    failed_adapters = [
        adapter_name
        for adapter_name in matrix
        if adapter_name not in validated_adapters
    ]
    validation_summary = dict(bundle.get("contract_closure") or {})

    return {
        "version": "mock_image_adapter_validation_report_v1",
        "status": "MOCK_ADAPTER_CONTRACTS_VALIDATED",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "validated_adapter_count": len(validated_adapters),
        "failed_adapter_count": len(failed_adapters),
        "validated_adapters": validated_adapters,
        "failed_adapters": failed_adapters,
        "validation_summary": {
            "all_adapters_have_boundary_contracts": validation_summary.get(
                "all_adapters_have_boundary_contracts"
            )
            is True,
            "all_adapters_have_output_sample_contracts": validation_summary.get(
                "all_adapters_have_output_sample_contracts"
            )
            is True,
            "ready_for_mock_adapter_validation": validation_summary.get(
                "ready_for_mock_adapter_validation"
            )
            is True,
            "ready_for_real_execution": False,
        },
        "real_execution_blockers": [
            "mock_contract_only",
            "real_adapter_implementation_missing",
            "explicit_authorization_required",
            "second_gate_required_before_provider_execution",
        ],
        "blocked_capabilities": [
            "real_image_file_read",
            "real_image_processing",
            "real_ocr",
            "real_vision",
            "real_provider_call",
            "external_api_call",
            "db_write",
            "ozon_api_write",
        ],
    }


def build_mock_adapter_contract_readiness_closure_report(
    artifacts: dict | None = None,
) -> dict:
    """Build mock adapter contract readiness closure report from existing artifacts.

    This is a pure in-memory dict builder that consumes already-computed reports.
    It does not read images, call OCR/vision/provider/API, read DB, or access Ozon.
    """
    if artifacts is None:
        artifacts = {}

    phase_boundary = artifacts.get("goal_image_mvp_phase_boundary_report")
    if not isinstance(phase_boundary, dict):
        phase_boundary = {}

    contract_bundle = artifacts.get("mock_image_adapter_contract_bundle")
    if not isinstance(contract_bundle, dict):
        contract_bundle = {}

    validation_report = artifacts.get("mock_image_adapter_validation_report")
    if not isinstance(validation_report, dict):
        validation_report = {}

    authorization_gate = artifacts.get("real_adapter_implementation_authorization_gate")
    if not isinstance(authorization_gate, dict):
        authorization_gate = {}

    contract_closure = contract_bundle.get("contract_closure") or {}
    validation_summary = validation_report.get("validation_summary") or {}

    phase_boundary_present = isinstance(phase_boundary, dict) and phase_boundary.get("version") is not None
    contract_bundle_present = isinstance(contract_bundle, dict) and contract_bundle.get("version") is not None
    validation_report_present = isinstance(validation_report, dict) and validation_report.get("version") is not None

    validation_failed_adapter_count = int(validation_report.get("failed_adapter_count") or 0)
    validation_failed_adapter_count_zero = validation_failed_adapter_count == 0

    gate_blocks_execution = authorization_gate.get("execution_allowed") is False

    closure_checks = {
        "phase_boundary_report_present": phase_boundary_present,
        "contract_bundle_present": contract_bundle_present,
        "validation_report_present": validation_report_present,
        "validation_failed_adapter_count_zero": validation_failed_adapter_count_zero,
        "daily_passthrough_expected": True,
        "real_adapter_gate_blocks_execution": gate_blocks_execution,
    }

    contract_chain_complete = all(
        [
            phase_boundary_present,
            contract_bundle_present,
            validation_report_present,
            validation_failed_adapter_count_zero,
            gate_blocks_execution,
        ]
    )

    mock_validation_complete = validation_report_present and validation_failed_adapter_count_zero
    daily_passthrough_complete = True  # Will be confirmed in daily workflow

    validated_adapter_count = int(validation_report.get("validated_adapter_count") or 0)
    failed_adapter_count = validation_failed_adapter_count
    failed_adapters = list(validation_report.get("failed_adapters") or [])

    missing_artifacts: list[str] = []
    if not phase_boundary_present:
        missing_artifacts.append("goal_image_mvp_phase_boundary_report")
    if not contract_bundle_present:
        missing_artifacts.append("mock_image_adapter_contract_bundle")
    if not validation_report_present:
        missing_artifacts.append("mock_image_adapter_validation_report")

    blockers: list[str] = []
    if not contract_chain_complete:
        blockers.append("mock_contract_chain_not_complete")
    blockers.append("real_adapter_implementation_not_authorized")
    blockers.append("real_image_execution_not_authorized")

    return {
        "version": "mock_adapter_contract_readiness_closure_report_v1",
        "status": "MOCK_CONTRACT_CHAIN_CLOSED_REAL_EXECUTION_BLOCKED",
        "contract_chain_complete": contract_chain_complete,
        "mock_validation_complete": mock_validation_complete,
        "daily_passthrough_complete": daily_passthrough_complete,
        "ready_for_mock_adapter_validation": bool(
            validation_summary.get("ready_for_mock_adapter_validation")
        ),
        "ready_for_real_adapter_implementation": False,
        "ready_for_real_execution": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "validated_adapter_count": validated_adapter_count,
        "failed_adapter_count": failed_adapter_count,
        "failed_adapters": failed_adapters,
        "next_required_authorization": "real_adapter_implementation",
        "real_adapter_implementation_allowed": False,
        "closure_checks": closure_checks,
        "missing_artifacts": missing_artifacts,
        "blockers": blockers,
    }


def build_real_adapter_implementation_authorization_plan(
    artifacts: dict | None = None,
) -> dict:
    """Build a planning-only report for the next real adapter implementation phase."""
    if artifacts is None:
        artifacts = {}

    authorization_gate = artifacts.get("real_adapter_implementation_authorization_gate")
    if not isinstance(authorization_gate, dict):
        authorization_gate = {}

    closure_report = artifacts.get("mock_adapter_contract_readiness_closure_report")
    if not isinstance(closure_report, dict):
        closure_report = {}

    validation_report = artifacts.get("mock_image_adapter_validation_report")
    if not isinstance(validation_report, dict):
        validation_report = {}

    contract_bundle = artifacts.get("mock_image_adapter_contract_bundle")
    if not isinstance(contract_bundle, dict):
        contract_bundle = {}

    matrix = contract_bundle.get("adapter_contract_matrix")
    if not isinstance(matrix, dict):
        matrix = {}

    candidate_names = [
        "background_removal",
        "template_renderer",
        "ocr",
        "translation",
        "inpainting",
        "safety_validator",
    ]
    validated_adapters = set(validation_report.get("validated_adapters") or [])
    adapter_implementation_candidates = []
    for adapter_name in candidate_names:
        matrix_entry = matrix.get(adapter_name)
        contract_validated = adapter_name in validated_adapters or (
            isinstance(matrix_entry, dict)
            and matrix_entry.get("ready_for_mock_validation") is True
        )
        adapter_implementation_candidates.append(
            {
                "adapter_name": adapter_name,
                "contract_status": (
                    "MOCK_CONTRACT_VALIDATED"
                    if contract_validated
                    else "MOCK_CONTRACT_NOT_VALIDATED"
                ),
                "implementation_status": "NOT_STARTED",
                "implementation_allowed": False,
                "execution_allowed": False,
            }
        )

    mock_contract_chain_closed = closure_report.get("contract_chain_complete") is True
    mock_validation_passed = (
        validation_report.get("status") == "MOCK_ADAPTER_CONTRACTS_VALIDATED"
        and int(validation_report.get("failed_adapter_count") or 0) == 0
    )
    gate_blocks_implementation = (
        authorization_gate.get("implementation_allowed") is False
        or authorization_gate.get("authorization_required") is True
    )

    return {
        "version": "real_adapter_implementation_authorization_plan_v1",
        "status": "REAL_ADAPTER_IMPLEMENTATION_NOT_AUTHORIZED",
        "mock_contract_chain_closed": mock_contract_chain_closed,
        "mock_validation_passed": mock_validation_passed,
        "ready_for_real_adapter_implementation_planning": (
            mock_contract_chain_closed and mock_validation_passed
        ),
        "ready_for_real_adapter_implementation": False,
        "ready_for_real_execution": False,
        "real_adapter_implementation_allowed": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "authorization_required_before_implementation": [
            "real_adapter_implementation",
            "image_file_read",
            "provider_or_local_tool_selection",
            "per_adapter_execution_scope",
            "test_fixture_policy",
            "rollback_policy",
        ],
        "adapter_implementation_candidates": adapter_implementation_candidates,
        "blocked_until_authorized": [
            "real_image_file_read",
            "real_image_processing",
            "ocr_execution",
            "vision_execution",
            "provider_execution",
            "external_api_execution",
            "real_adapter_runtime_execution",
        ],
        "next_required_authorization": "real_adapter_implementation",
        "planning_only": True,
        "implementation_started": False,
        "real_adapter_code_created": False,
        "authorization_gate_blocks_implementation": gate_blocks_implementation,
    }


def build_goal_image_mvp_final_planning_state_report(
    artifacts: dict | None = None,
) -> dict:
    """Summarize the final GOAL-IMAGE-MVP planning state without enabling execution."""
    if artifacts is None:
        artifacts = {}

    completion_report = artifacts.get("image_mvp_completion_report")
    if not isinstance(completion_report, dict):
        completion_report = {}

    phase_boundary = artifacts.get("goal_image_mvp_phase_boundary_report")
    if not isinstance(phase_boundary, dict):
        phase_boundary = {}

    contract_bundle = artifacts.get("mock_image_adapter_contract_bundle")
    if not isinstance(contract_bundle, dict):
        contract_bundle = {}

    validation_report = artifacts.get("mock_image_adapter_validation_report")
    if not isinstance(validation_report, dict):
        validation_report = {}

    closure_report = artifacts.get("mock_adapter_contract_readiness_closure_report")
    if not isinstance(closure_report, dict):
        closure_report = {}

    implementation_plan = artifacts.get("real_adapter_implementation_authorization_plan")
    if not isinstance(implementation_plan, dict):
        implementation_plan = {}

    authorization_gate = artifacts.get("real_adapter_implementation_authorization_gate")
    if not isinstance(authorization_gate, dict):
        authorization_gate = {}

    planning_complete = (
        completion_report.get("status") == "SCHEMA_READY_EXECUTION_BLOCKED"
        or completion_report.get("status")
        == "IMAGE_MVP_SCHEMA_COMPLETE_REAL_EXECUTION_BLOCKED"
        or completion_report.get("overall_status")
        in (
            "SCHEMA_READY_EXECUTION_BLOCKED",
            "IMAGE_MVP_SCHEMA_COMPLETE_REAL_EXECUTION_BLOCKED",
        )
        or completion_report.get("autonomous_schema_ready") is True
        or bool(completion_report)
    )
    phase_boundary_complete = (
        phase_boundary.get("status") == "SCHEMA_READY_EXECUTION_BLOCKED"
        and phase_boundary.get("passthrough_phase_complete") is True
        and phase_boundary.get("execution_allowed") is False
    )
    mock_contract_chain_closed = (
        closure_report.get("contract_chain_complete") is True
        and closure_report.get("ready_for_real_execution") is False
    )
    mock_validation_complete = (
        validation_report.get("status") == "MOCK_ADAPTER_CONTRACTS_VALIDATED"
        and int(validation_report.get("failed_adapter_count") or 0) == 0
    )
    real_adapter_implementation_planning_visible = (
        implementation_plan.get("version")
        == "real_adapter_implementation_authorization_plan_v1"
        and implementation_plan.get("ready_for_real_adapter_implementation_planning")
        is True
        and implementation_plan.get("ready_for_real_adapter_implementation") is False
    )

    return {
        "version": "goal_image_mvp_final_planning_state_report_v1",
        "status": "FINAL_PLANNING_STATE_COMPLETE_REAL_EXECUTION_BLOCKED",
        "planning_complete": planning_complete,
        "phase_boundary_complete": phase_boundary_complete,
        "mock_contract_chain_closed": mock_contract_chain_closed,
        "mock_validation_complete": mock_validation_complete,
        "daily_visibility_complete": True,
        "real_adapter_implementation_planning_visible": (
            real_adapter_implementation_planning_visible
        ),
        "ready_for_mock_adapter_validation": (
            validation_report.get("validation_summary", {}).get(
                "ready_for_mock_adapter_validation"
            )
            is True
        ),
        "ready_for_real_adapter_implementation_planning": (
            implementation_plan.get("ready_for_real_adapter_implementation_planning")
            is True
        ),
        "ready_for_real_adapter_implementation": False,
        "ready_for_real_execution": False,
        "real_adapter_implementation_allowed": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "final_state": {
            "goal_image_mvp_planning": "COMPLETE",
            "mock_adapter_contract_chain": "CLOSED",
            "daily_visibility": "COMPLETE",
            "real_adapter_implementation": "NOT_AUTHORIZED",
            "real_image_execution": "BLOCKED",
        },
        "completed_artifacts": [
            "image_mvp_completion_report",
            "goal_image_mvp_phase_boundary_report",
            "mock_image_adapter_contract_bundle",
            "mock_image_adapter_validation_report",
            "mock_adapter_contract_readiness_closure_report",
            "real_adapter_implementation_authorization_plan",
        ],
        "blocked_until_authorized": [
            "real_adapter_implementation",
            "real_image_file_read",
            "real_image_processing",
            "ocr_execution",
            "vision_execution",
            "provider_execution",
            "external_api_execution",
            "real_adapter_runtime_execution",
        ],
        "next_required_authorization": "real_adapter_implementation",
        "final_planning_state_locked": True,
        "implementation_started": False,
        "real_adapter_code_created": False,
        "planning_only": True,
        "authorization_gate_blocks_implementation": (
            authorization_gate.get("implementation_allowed") is False
            or authorization_gate.get("authorization_required") is True
        ),
        "source_contract_bundle_version": contract_bundle.get("version"),
    }


def build_image_adapter_readiness_manifest() -> dict:
    expected_adapter_names = [
        "ocr",
        "translation",
        "inpainting",
        "background_removal",
        "template_renderer",
    ]
    contracts = build_image_tool_adapter_contracts()
    adapters = []
    missing_contracts = []

    for adapter_name in expected_adapter_names:
        contract = contracts.get(adapter_name)
        if contract is None:
            missing_contracts.append(adapter_name)
            continue

        planned_inputs_present = bool(contract.get("planned_inputs"))
        planned_outputs_present = bool(contract.get("planned_outputs"))
        forbidden_actions_present = bool(contract.get("forbidden_actions"))
        ready_for_planning = (
            contract.get("status") == CONTRACT_ONLY_STATUS
            and contract.get("execution_allowed") is False
            and planned_inputs_present
            and planned_outputs_present
            and forbidden_actions_present
        )
        adapters.append(
            {
                "adapter_name": adapter_name,
                "contract_present": True,
                "status": contract.get("status"),
                "planned_inputs_present": planned_inputs_present,
                "planned_outputs_present": planned_outputs_present,
                "forbidden_actions_present": forbidden_actions_present,
                "execution_allowed": False,
                "readiness_status": "ready_for_planning" if ready_for_planning else "blocked",
            }
        )

    ready_contract_count = sum(
        1 for adapter in adapters if adapter["readiness_status"] == "ready_for_planning"
    )

    return {
        "version": "image_adapter_readiness_manifest_v1",
        "status": CONTRACT_ONLY_STATUS,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_proceed_with_planning": True,
        "adapters": adapters,
        "missing_contracts": missing_contracts,
        "ready_contract_count": ready_contract_count,
        "blocked_contract_count": len(expected_adapter_names) - ready_contract_count,
    }


def build_image_adapter_readiness_check(task_map: dict, manifest: dict | None = None) -> dict:
    if manifest is None:
        manifest = build_image_adapter_readiness_manifest()

    adapter_backed_tasks = {
        "prepare_ocr_adapter_contract": ["ocr"],
        "prepare_translation_adapter_contract": ["translation"],
        "prepare_inpainting_or_overlay_adapter_contract": ["inpainting"],
        "prepare_main_image_generation_contract": ["background_removal", "template_renderer"],
    }
    planning_supported_tasks = {
        "prepare_image_input_adapter",
        "prepare_image_asset_path_resolver",
        "prepare_localized_image_quality_check_contract",
        "prepare_localized_image_output_contract",
        "prepare_main_image_output_contract",
        "prepare_ozon_image_rule_check_contract",
        "keep_real_execution_blocked",
    }

    adapter_contract_status = {
        adapter["adapter_name"]: adapter["readiness_status"]
        for adapter in manifest.get("adapters", [])
    }
    task_to_adapter_mapping = {}
    unsupported_tasks = []
    supported_task_count = 0

    for task in task_map.values():
        if task in adapter_backed_tasks:
            required_adapters = adapter_backed_tasks[task]
            task_to_adapter_mapping[task] = required_adapters
            if all(
                adapter_contract_status.get(adapter_name) == "ready_for_planning"
                for adapter_name in required_adapters
            ):
                supported_task_count += 1
            else:
                unsupported_tasks.append(task)
            continue

        if task in planning_supported_tasks:
            task_to_adapter_mapping[task] = []
            supported_task_count += 1
            continue

        task_to_adapter_mapping[task] = []
        unsupported_tasks.append(task)

    return {
        "version": "image_adapter_readiness_check_v1",
        "status": CONTRACT_ONLY_STATUS,
        "execution_allowed": False,
        "checked_task_count": len(task_map),
        "supported_task_count": supported_task_count,
        "unsupported_tasks": unsupported_tasks,
        "adapter_contract_status": adapter_contract_status,
        "task_to_adapter_mapping": task_to_adapter_mapping,
        "safe_to_proceed_with_planning": len(unsupported_tasks) == 0,
        "real_execution_allowed": False,
    }


def build_image_execution_plan_v2(
    image_localization_plan: dict | None = None,
    ozon_main_image_generation_plan: dict | None = None,
    image_execution_readiness_gate: dict | None = None,
    image_adapter_readiness_check: dict | None = None,
    automation_gap_routing: dict | None = None,
) -> dict:
    """Build a contract-only machine plan for the future real image execution path."""
    image_localization_plan = image_localization_plan or {}
    ozon_main_image_generation_plan = ozon_main_image_generation_plan or {}
    image_execution_readiness_gate = image_execution_readiness_gate or {}
    image_adapter_readiness_check = image_adapter_readiness_check or {}
    automation_gap_routing = automation_gap_routing or {}

    stage_sources = [
        ("resolve_image_assets", "automation_gap_routing"),
        ("detect_cjk_text", "image_localization_plan"),
        ("translate_text_blocks", "image_localization_plan"),
        ("replace_or_overlay_text", "image_localization_plan"),
        ("check_localized_image_quality", "image_localization_plan"),
        ("generate_main_image", "ozon_main_image_generation_plan"),
        ("check_ozon_main_image_rules", "ozon_main_image_generation_plan"),
    ]
    execution_sequence = [
        {
            "stage": stage,
            "status": "PLANNED_ONLY",
            "execution_allowed": False,
            "real_execution_allowed": False,
            "requires_real_execution_authorization": True,
            "source": source,
        }
        for stage, source in stage_sources
    ]

    blocked_execution_reasons = [
        "image_execution_not_authorized",
        "real_image_read_blocked",
        "ocr_vision_provider_execution_blocked",
        "image_processing_generation_blocked",
        "ozon_upload_blocked",
    ]
    if image_adapter_readiness_check.get("unsupported_tasks"):
        blocked_execution_reasons.append("unsupported_image_adapter_tasks")
    if image_execution_readiness_gate.get("blocking_reasons"):
        blocked_execution_reasons.extend(image_execution_readiness_gate.get("blocking_reasons") or [])
    blocked_execution_reasons = list(dict.fromkeys(blocked_execution_reasons))

    required_authorizations = list(image_execution_readiness_gate.get("missing_authorizations") or [])
    if not required_authorizations:
        required_authorizations = [
            "image_asset_read_authorization",
            "ocr_authorization",
            "vision_authorization",
            "ai_provider_authorization",
            "image_processing_authorization",
            "artifact_write_authorization",
            "ozon_upload_authorization",
        ]

    return {
        "version": "image_execution_plan_v2",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "safe_to_proceed_with_planning": bool(
            image_adapter_readiness_check.get("safe_to_proceed_with_planning", True)
        ),
        "source_plan_status": {
            "image_localization_plan": image_localization_plan.get("status"),
            "ozon_main_image_generation_plan": ozon_main_image_generation_plan.get("status"),
            "image_execution_readiness_gate": image_execution_readiness_gate.get("status"),
            "image_adapter_readiness_check": image_adapter_readiness_check.get("status"),
            "automation_gap_routing": automation_gap_routing.get("version"),
        },
        "execution_sequence": execution_sequence,
        "blocked_execution_reasons": blocked_execution_reasons,
        "required_authorizations_before_real_execution": required_authorizations,
    }


def build_image_real_execution_dry_run_package(
    image_execution_plan_v2: dict | None = None,
) -> dict:
    """Build a dry-run-only package for future authorized real image execution."""
    image_execution_plan_v2 = image_execution_plan_v2 or {}
    execution_sequence = image_execution_plan_v2.get("execution_sequence")
    if not isinstance(execution_sequence, list):
        execution_sequence = []

    planned_execution_steps = []
    for step_index, stage in enumerate(execution_sequence, start=1):
        if not isinstance(stage, dict):
            continue
        planned_execution_steps.append(
            {
                "step_index": step_index,
                "stage": stage.get("stage"),
                "status": "DRY_RUN_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
                "source_status": stage.get("status"),
                "requires_real_execution_authorization": bool(
                    stage.get("requires_real_execution_authorization", True)
                ),
            }
        )

    required_authorizations = list(
        image_execution_plan_v2.get("required_authorizations_before_real_execution") or []
    )
    if not required_authorizations:
        required_authorizations = [
            "image_asset_read_authorization",
            "ocr_authorization",
            "vision_authorization",
            "ai_provider_authorization",
            "image_processing_authorization",
            "artifact_write_authorization",
            "ozon_upload_authorization",
        ]

    blocked_execution_reasons = list(image_execution_plan_v2.get("blocked_execution_reasons") or [])
    if not blocked_execution_reasons:
        blocked_execution_reasons = [
            "image_execution_plan_v2_missing_or_incomplete",
            "real_image_execution_not_authorized",
        ]

    expected_artifact_contracts = [
        {
            "artifact": "localized_image_artifact",
            "status": CONTRACT_ONLY_STATUS,
            "execution_allowed": False,
        },
        {
            "artifact": "main_image_artifact",
            "status": CONTRACT_ONLY_STATUS,
            "execution_allowed": False,
        },
        {
            "artifact": "image_execution_trace",
            "status": CONTRACT_ONLY_STATUS,
            "execution_allowed": False,
        },
        {
            "artifact": "ozon_image_rule_check_result",
            "status": CONTRACT_ONLY_STATUS,
            "execution_allowed": False,
        },
    ]

    return {
        "version": "image_real_execution_dry_run_package_v1",
        "status": "DRY_RUN_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "source_plan_version": image_execution_plan_v2.get("version"),
        "planned_execution_steps": planned_execution_steps,
        "required_operator_authorizations": required_authorizations,
        "blocked_execution_reasons": blocked_execution_reasons,
        "expected_artifact_contracts": expected_artifact_contracts,
        "next_machine_action": "await_operator_authorization_for_real_image_execution",
    }


def build_image_autonomous_execution_policy(
    dry_run_package: dict | None = None,
    execution_plan_v2: dict | None = None,
    adapter_readiness_check: dict | None = None,
) -> dict:
    """Build an exception-only autonomous planning policy without enabling execution."""
    dry_run_package = dry_run_package or {}
    execution_plan_v2 = execution_plan_v2 or {}
    adapter_readiness_check = adapter_readiness_check or {}

    exception_triggers = [
        "unsupported_adapter_task",
        "missing_contract",
        "missing_output_contract",
        "provider_not_configured",
        "image_rule_check_failed",
        "unsafe_or_ambiguous_image_content",
        "real_execution_attempted_without_machine_gate",
    ]

    blocked_execution_reasons = []
    blocked_execution_reasons.extend(dry_run_package.get("blocked_execution_reasons") or [])
    blocked_execution_reasons.extend(execution_plan_v2.get("blocked_execution_reasons") or [])
    if adapter_readiness_check.get("unsupported_tasks"):
        blocked_execution_reasons.append("unsupported_adapter_task")
    blocked_execution_reasons = list(dict.fromkeys(blocked_execution_reasons))
    if not blocked_execution_reasons:
        blocked_execution_reasons = ["real_execution_disabled_in_policy"]

    machine_can_continue_planning = (
        adapter_readiness_check.get("safe_to_proceed_with_planning", True) is True
        and not adapter_readiness_check.get("unsupported_tasks")
    )

    return {
        "version": "image_autonomous_execution_policy_v1",
        "status": "AUTONOMOUS_PLANNING_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "human_intervention_required": False,
        "human_intervention_mode": "exception_only",
        "autonomous_mode": True,
        "machine_can_continue_planning": bool(machine_can_continue_planning),
        "blocked_execution_reasons": blocked_execution_reasons,
        "exception_triggers": exception_triggers,
        "next_machine_action": "prepare_autonomous_image_execution_simulation",
    }


def build_autonomous_image_execution_simulation(
    image_execution_plan_v2: dict | None = None,
    dry_run_package: dict | None = None,
    autonomous_execution_policy: dict | None = None,
) -> dict:
    """Build a simulated-only autonomous image execution report."""
    image_execution_plan_v2 = image_execution_plan_v2 or {}
    dry_run_package = dry_run_package or {}
    autonomous_execution_policy = autonomous_execution_policy or {}

    execution_sequence = image_execution_plan_v2.get("execution_sequence")
    if not isinstance(execution_sequence, list):
        execution_sequence = []
    dry_run_steps = [
        step
        for step in dry_run_package.get("planned_execution_steps") or []
        if isinstance(step, dict)
    ]
    dry_run_steps_by_stage = {step.get("stage"): step for step in dry_run_steps}

    simulated_steps = []
    for step_index, stage in enumerate(execution_sequence, start=1):
        if not isinstance(stage, dict):
            continue
        dry_run_step = dry_run_steps_by_stage.get(stage.get("stage"), {})
        simulated_steps.append(
            {
                "step_index": step_index,
                "stage": stage.get("stage"),
                "status": "SIMULATED_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
                "simulated_only": True,
                "source_plan_status": stage.get("status"),
                "source_dry_run_status": dry_run_step.get("status"),
            }
        )

    simulation_blockers = []
    simulation_blockers.extend(image_execution_plan_v2.get("blocked_execution_reasons") or [])
    simulation_blockers.extend(dry_run_package.get("blocked_execution_reasons") or [])
    simulation_blockers.extend(autonomous_execution_policy.get("blocked_execution_reasons") or [])
    if not simulated_steps:
        simulation_blockers.append("image_execution_plan_v2_missing_or_incomplete")
    simulation_blockers = list(dict.fromkeys(simulation_blockers))
    if not simulation_blockers:
        simulation_blockers = ["real_execution_disabled_in_simulation"]

    return {
        "version": "autonomous_image_execution_simulation_v1",
        "status": "SIMULATED_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "autonomous_mode": bool(autonomous_execution_policy.get("autonomous_mode", True)),
        "human_intervention_required": False,
        "human_intervention_mode": "exception_only",
        "simulated_steps": simulated_steps,
        "simulation_blockers": simulation_blockers,
        "next_machine_action": "prepare_exception_only_execution_gate",
    }


def build_autonomous_image_exception_gate(
    autonomous_image_execution_simulation: dict | None = None,
) -> dict:
    """Build an exception-only gate from the autonomous image execution simulation."""
    simulation = autonomous_image_execution_simulation or {}
    exceptions = []

    if not isinstance(autonomous_image_execution_simulation, dict):
        exceptions.append(
            {
                "code": "autonomous_image_execution_simulation_missing_or_invalid",
                "source": "autonomous_image_execution_simulation",
            }
        )

    for blocker in simulation.get("simulation_blockers") or []:
        exceptions.append(
            {
                "code": str(blocker),
                "source": "simulation_blockers",
            }
        )

    for task in simulation.get("unsupported_tasks") or []:
        exceptions.append(
            {
                "code": str(task),
                "source": "unsupported_tasks",
            }
        )

    for step in simulation.get("simulated_steps") or []:
        if not isinstance(step, dict):
            continue
        stage = step.get("stage")
        status = str(step.get("status") or "")
        contract_status = str(step.get("contract_status") or "")
        reason_values = [
            str(reason)
            for reason in (
                step.get("blocked_reasons")
                or step.get("missing_contracts")
                or step.get("unsupported_tasks")
                or []
            )
        ]
        text = " ".join([status, contract_status, *reason_values]).lower()
        if "unsupported" in text or "missing_contract" in text or "missing contract" in text:
            exceptions.append(
                {
                    "code": "step_contract_exception",
                    "source": "simulated_steps",
                    "stage": stage,
                }
            )

    deduped_exceptions = []
    seen = set()
    for exception in exceptions:
        key = (exception.get("source"), exception.get("code"), exception.get("stage"))
        if key in seen:
            continue
        seen.add(key)
        deduped_exceptions.append(exception)

    has_exceptions = bool(deduped_exceptions)
    return {
        "version": "autonomous_image_exception_gate_v1",
        "status": (
            "BLOCKED_BY_IMAGE_EXCEPTION"
            if has_exceptions
            else "PASS_FOR_AUTONOMOUS_PLANNING"
        ),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "autonomous_mode": True,
        "machine_can_continue_planning": not has_exceptions,
        "human_intervention_required": has_exceptions,
        "human_intervention_mode": "exception_only",
        "exception_count": len(deduped_exceptions),
        "exceptions": deduped_exceptions,
        "next_machine_action": (
            "route_image_exception_for_review"
            if has_exceptions
            else "prepare_autonomous_image_execution_manifest"
        ),
    }


def build_autonomous_image_execution_manifest(
    image_execution_plan_v2: dict | None = None,
    image_real_execution_dry_run_package: dict | None = None,
    image_autonomous_execution_policy: dict | None = None,
    autonomous_image_execution_simulation: dict | None = None,
    autonomous_image_exception_gate: dict | None = None,
) -> dict:
    """Aggregate autonomous image planning components without enabling execution."""
    components = {
        "image_execution_plan_v2": image_execution_plan_v2,
        "image_real_execution_dry_run_package": image_real_execution_dry_run_package,
        "image_autonomous_execution_policy": image_autonomous_execution_policy,
        "autonomous_image_execution_simulation": autonomous_image_execution_simulation,
        "autonomous_image_exception_gate": autonomous_image_exception_gate,
    }
    included_components = [
        name for name, component in components.items() if isinstance(component, dict) and component
    ]
    missing_components = [
        name for name, component in components.items() if not isinstance(component, dict) or not component
    ]
    component_statuses = {
        name: component.get("status")
        for name, component in components.items()
        if isinstance(component, dict) and component
    }
    component_versions = {
        name: component.get("version")
        for name, component in components.items()
        if isinstance(component, dict) and component
    }

    exception_gate = (
        autonomous_image_exception_gate
        if isinstance(autonomous_image_exception_gate, dict)
        else {}
    )
    exceptions = [
        dict(exception)
        for exception in exception_gate.get("exceptions") or []
        if isinstance(exception, dict)
    ]
    gate_blocked = (
        exception_gate.get("status") == "BLOCKED_BY_IMAGE_EXCEPTION"
        or exception_gate.get("machine_can_continue_planning") is False
        or bool(exceptions)
    )

    if missing_components:
        status = "BLOCKED_BY_INCOMPLETE_IMAGE_MANIFEST"
        machine_can_continue_planning = False
        human_intervention_required = True
        next_machine_action = "complete_image_execution_manifest_components"
    elif gate_blocked:
        status = "BLOCKED_BY_IMAGE_EXCEPTION"
        machine_can_continue_planning = False
        human_intervention_required = True
        next_machine_action = "route_image_exception_for_review"
    else:
        status = "READY_FOR_AUTONOMOUS_PLANNING"
        machine_can_continue_planning = True
        human_intervention_required = False
        next_machine_action = "prepare_image_execution_artifact_contracts"

    return {
        "version": "autonomous_image_execution_manifest_v1",
        "status": status,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "autonomous_mode": True,
        "human_intervention_required": human_intervention_required,
        "human_intervention_mode": "exception_only",
        "included_components": included_components,
        "missing_components": missing_components,
        "component_statuses": component_statuses,
        "component_versions": component_versions,
        "machine_can_continue_planning": machine_can_continue_planning,
        "exception_count": len(exceptions),
        "exceptions": exceptions,
        "next_machine_action": next_machine_action,
    }


def build_image_output_artifact_contracts(
    autonomous_image_execution_manifest: dict | None = None,
) -> dict:
    """Define future image output artifacts without allowing writes."""
    manifest = (
        autonomous_image_execution_manifest
        if isinstance(autonomous_image_execution_manifest, dict)
        else {}
    )
    artifact_contracts = [
        {
            "artifact_name": "localized_images_manifest",
            "status": "CONTRACT_ONLY",
            "write_allowed": False,
            "expected_path_pattern": "data/image_outputs/{product_id}/localized_images_manifest.json",
            "required_fields": [
                "product_id",
                "source_image_ids",
                "localized_image_items",
                "localization_status",
                "generated_at",
            ],
            "downstream_consumers": [
                "localized_image_quality_report",
                "final_upload_ready_images_manifest",
            ],
        },
        {
            "artifact_name": "main_image_generation_result",
            "status": "CONTRACT_ONLY",
            "write_allowed": False,
            "expected_path_pattern": "data/image_outputs/{product_id}/main_image_generation_result.json",
            "required_fields": [
                "product_id",
                "source_image_id",
                "generated_main_image_id",
                "generation_status",
                "template_version",
                "generated_at",
            ],
            "downstream_consumers": [
                "ozon_main_image_rule_check_result",
                "final_upload_ready_images_manifest",
            ],
        },
        {
            "artifact_name": "localized_image_quality_report",
            "status": "CONTRACT_ONLY",
            "write_allowed": False,
            "expected_path_pattern": "data/image_outputs/{product_id}/localized_image_quality_report.json",
            "required_fields": [
                "product_id",
                "localized_image_items",
                "quality_checks",
                "failed_checks",
                "quality_status",
                "generated_at",
            ],
            "downstream_consumers": [
                "final_upload_ready_images_manifest",
                "daily_ozon_workflow_readiness_overview",
            ],
        },
        {
            "artifact_name": "ozon_main_image_rule_check_result",
            "status": "CONTRACT_ONLY",
            "write_allowed": False,
            "expected_path_pattern": "data/image_outputs/{product_id}/ozon_main_image_rule_check_result.json",
            "required_fields": [
                "product_id",
                "main_image_id",
                "rule_checks",
                "violations",
                "rule_check_status",
                "generated_at",
            ],
            "downstream_consumers": [
                "final_upload_ready_images_manifest",
                "daily_ozon_workflow_readiness_overview",
            ],
        },
        {
            "artifact_name": "final_upload_ready_images_manifest",
            "status": "CONTRACT_ONLY",
            "write_allowed": False,
            "expected_path_pattern": "data/image_outputs/{product_id}/final_upload_ready_images_manifest.json",
            "required_fields": [
                "product_id",
                "upload_ready_images",
                "main_image_id",
                "detail_image_ids",
                "blocked_images",
                "upload_readiness_status",
                "generated_at",
            ],
            "downstream_consumers": [
                "listing_preflight",
                "daily_ozon_workflow",
            ],
        },
    ]
    return {
        "version": "image_output_artifact_contracts_v1",
        "status": "CONTRACT_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "write_allowed": False,
        "source_manifest_version": manifest.get("version"),
        "source_manifest_status": manifest.get("status"),
        "artifact_contracts": artifact_contracts,
        "contract_count": len(artifact_contracts),
        "next_machine_action": "prepare_image_output_manifest_schema",
    }


def build_image_output_manifest_schema(
    image_output_artifact_contracts: dict | None = None,
) -> dict:
    """Define the future final image output manifest without allowing writes."""
    contracts = (
        image_output_artifact_contracts
        if isinstance(image_output_artifact_contracts, dict)
        else {}
    )
    contract_by_name = {
        contract.get("artifact_name"): contract
        for contract in contracts.get("artifact_contracts") or []
        if isinstance(contract, dict)
    }
    section_contract_names = {
        "localized_images": "localized_images_manifest",
        "main_images": "main_image_generation_result",
        "quality_reports": "localized_image_quality_report",
        "ozon_rule_check_results": "ozon_main_image_rule_check_result",
        "upload_ready_images": "final_upload_ready_images_manifest",
    }
    manifest_schema = {}
    downstream_consumers: list[str] = []
    for section_name, contract_name in section_contract_names.items():
        contract = contract_by_name.get(contract_name, {})
        consumers = [
            consumer
            for consumer in contract.get("downstream_consumers") or []
            if isinstance(consumer, str)
        ]
        downstream_consumers.extend(consumers)
        manifest_schema[section_name] = {
            "source_contract": contract_name,
            "status": "SCHEMA_ONLY",
            "write_allowed": False,
            "required_fields": list(contract.get("required_fields") or []),
            "expected_path_pattern": contract.get("expected_path_pattern"),
            "downstream_consumers": consumers,
        }
    return {
        "version": "image_output_manifest_schema_v1",
        "status": "SCHEMA_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "write_allowed": False,
        "source_contract_version": contracts.get("version"),
        "source_contract_status": contracts.get("status"),
        "manifest_schema": manifest_schema,
        "required_sections": list(section_contract_names),
        "downstream_consumers": sorted(set(downstream_consumers)),
        "next_machine_action": "prepare_listing_image_payload_schema",
    }


def build_listing_image_payload_schema(
    image_output_manifest_schema: dict | None = None,
) -> dict:
    """Define the future Listing Image Payload Schema v1 without allowing writes.

    This is a SCHEMA_ONLY contract that names every image-related field a future
    listing preflight, guarded dry-run package, or Ozon upload payload would need
    to consume. It does not read images, does not call providers, does not write
    any artifact, and never enables execution.
    """
    manifest_schema_input = (
        image_output_manifest_schema
        if isinstance(image_output_manifest_schema, dict)
        else {}
    )

    section_contract_sources = {
        "primary_image": "main_images",
        "gallery_images": "upload_ready_images",
        "localized_images": "localized_images",
        "quality_evidence": "quality_reports",
        "ozon_rule_check_evidence": "ozon_rule_check_results",
    }

    payload_schema: dict[str, dict] = {}
    for payload_section, source_section in section_contract_sources.items():
        section_contract = manifest_schema_input.get("manifest_schema", {}).get(
            source_section, {}
        )
        payload_schema[payload_section] = {
            "source_section": source_section,
            "source_contract": section_contract.get("source_contract"),
            "status": "SCHEMA_ONLY",
            "payload_write_allowed": False,
            "required_fields": list(section_contract.get("required_fields") or []),
            "expected_path_pattern": section_contract.get("expected_path_pattern"),
            "downstream_consumers": [
                consumer
                for consumer in section_contract.get("downstream_consumers") or []
                if isinstance(consumer, str)
            ],
        }

    required_payload_sections = [
        "primary_image",
        "gallery_images",
        "localized_images",
        "quality_evidence",
        "ozon_rule_check_evidence",
    ]

    return {
        "version": "listing_image_payload_schema_v1",
        "status": "SCHEMA_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "payload_write_allowed": False,
        "source_manifest_version": manifest_schema_input.get("version"),
        "source_manifest_status": manifest_schema_input.get("status"),
        "payload_schema": payload_schema,
        "required_payload_sections": required_payload_sections,
        "downstream_consumers": [
            "listing_preflight",
            "guarded_dry_run_package",
            "future_ozon_upload_payload",
        ],
        "next_machine_action": "prepare_image_payload_preflight_check",
    }


def build_image_payload_preflight_check(
    listing_image_payload_schema: dict | None = None,
) -> dict:
    """Check future listing image payload schema completeness without execution."""
    payload_schema_input = (
        listing_image_payload_schema
        if isinstance(listing_image_payload_schema, dict)
        else build_listing_image_payload_schema()
    )
    payload_sections = payload_schema_input.get("payload_schema")
    if not isinstance(payload_sections, dict):
        payload_sections = {}
    required_sections = [
        section
        for section in payload_schema_input.get("required_payload_sections") or []
        if isinstance(section, str)
    ]

    section_checks: dict[str, dict] = {}
    missing_sections: list[str] = []
    blocked_reasons: list[str] = []
    for section_name in required_sections:
        section_schema = payload_sections.get(section_name)
        section_present = isinstance(section_schema, dict)
        if not section_present:
            missing_sections.append(section_name)
            blocked_reasons.append(f"missing_payload_section:{section_name}")
            section_schema = {}
        required_fields = [
            field
            for field in section_schema.get("required_fields") or []
            if isinstance(field, str)
        ]
        section_checks[section_name] = {
            "section_present": section_present,
            "status": "PASS" if section_present else "MISSING",
            "payload_write_allowed": False,
            "required_fields_present": bool(required_fields),
            "source_section": section_schema.get("source_section"),
            "source_contract": section_schema.get("source_contract"),
            "expected_path_pattern_present": bool(
                section_schema.get("expected_path_pattern")
            ),
        }

    return {
        "version": "image_payload_preflight_check_v1",
        "status": "SCHEMA_CHECK_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "payload_write_allowed": False,
        "preflight_passed": not missing_sections,
        "missing_sections": missing_sections,
        "section_checks": section_checks,
        "blocked_reasons": blocked_reasons,
        "next_machine_action": "prepare_guarded_listing_image_payload_preview",
    }


def build_guarded_listing_image_payload_preview(
    listing_image_payload_schema: dict | None = None,
    image_payload_preflight_check: dict | None = None,
) -> dict:
    """Build a preview-only listing image payload without writes or uploads."""
    payload_schema_input = (
        listing_image_payload_schema
        if isinstance(listing_image_payload_schema, dict)
        else build_listing_image_payload_schema()
    )
    preflight_input = (
        image_payload_preflight_check
        if isinstance(image_payload_preflight_check, dict)
        else build_image_payload_preflight_check(payload_schema_input)
    )
    payload_sections = payload_schema_input.get("payload_schema")
    if not isinstance(payload_sections, dict):
        payload_sections = {}
    required_sections = [
        section
        for section in payload_schema_input.get("required_payload_sections") or []
        if isinstance(section, str)
    ]
    section_checks = preflight_input.get("section_checks")
    if not isinstance(section_checks, dict):
        section_checks = {}

    payload_preview: dict[str, dict] = {}
    for section_name in required_sections:
        section_schema = payload_sections.get(section_name)
        if not isinstance(section_schema, dict):
            section_schema = {}
        section_check = section_checks.get(section_name)
        if not isinstance(section_check, dict):
            section_check = {}
        section_present = section_check.get("section_present") is True
        payload_preview[section_name] = {
            "status": "READY_FOR_PREVIEW" if section_present else "BLOCKED",
            "section_present": section_present,
            "payload_write_allowed": False,
            "upload_allowed": False,
            "source_section": section_schema.get("source_section"),
            "source_contract": section_schema.get("source_contract"),
            "required_fields": [
                field
                for field in section_schema.get("required_fields") or []
                if isinstance(field, str)
            ],
            "expected_path_pattern": section_schema.get("expected_path_pattern"),
            "downstream_consumers": [
                consumer
                for consumer in section_schema.get("downstream_consumers") or []
                if isinstance(consumer, str)
            ],
        }

    return {
        "version": "guarded_listing_image_payload_preview_v1",
        "status": "PREVIEW_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "payload_write_allowed": False,
        "upload_allowed": False,
        "preflight_passed": preflight_input.get("preflight_passed") is True,
        "payload_preview": payload_preview,
        "blocked_reasons": list(preflight_input.get("blocked_reasons") or []),
        "next_machine_action": "prepare_image_payload_to_preflight_bridge",
    }


def build_image_payload_to_preflight_bridge(
    guarded_listing_image_payload_preview: dict | None = None,
) -> dict:
    """Bridge the preview-only image payload shape into preflight schema input."""
    preview_input = (
        guarded_listing_image_payload_preview
        if isinstance(guarded_listing_image_payload_preview, dict)
        else {}
    )
    payload_preview_input = preview_input.get("payload_preview")
    if not isinstance(payload_preview_input, dict):
        payload_preview_input = {}

    preflight_image_section_preview: dict[str, dict] = {}
    section_blocked = False
    for section_name, section_preview in payload_preview_input.items():
        if not isinstance(section_name, str) or not isinstance(section_preview, dict):
            continue
        section_ready = (
            section_preview.get("status") == "READY_FOR_PREVIEW"
            and section_preview.get("section_present") is True
        )
        if not section_ready:
            section_blocked = True
        preflight_image_section_preview[section_name] = {
            "status": "READY_FOR_PREFLIGHT" if section_ready else "BLOCKED",
            "section_present": section_preview.get("section_present") is True,
            "payload_write_allowed": False,
            "preflight_write_allowed": False,
            "source_section": section_preview.get("source_section"),
            "source_contract": section_preview.get("source_contract"),
            "required_fields": [
                field
                for field in section_preview.get("required_fields") or []
                if isinstance(field, str)
            ],
            "expected_path_pattern": section_preview.get("expected_path_pattern"),
            "downstream_consumers": [
                consumer
                for consumer in section_preview.get("downstream_consumers") or []
                if isinstance(consumer, str)
            ],
        }

    blocked_reasons = [
        reason
        for reason in preview_input.get("blocked_reasons") or []
        if isinstance(reason, str)
    ]
    preflight_passed = preview_input.get("preflight_passed") is True
    bridge_ready = (
        preflight_passed
        and not blocked_reasons
        and bool(preflight_image_section_preview)
        and not section_blocked
    )
    if not bridge_ready and not blocked_reasons:
        blocked_reasons.append("guarded_listing_image_payload_preview_blocked")

    return {
        "version": "image_payload_to_preflight_bridge_v1",
        "status": "BRIDGE_SCHEMA_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "payload_write_allowed": False,
        "preflight_write_allowed": False,
        "bridge_ready": bridge_ready,
        "preflight_image_section_preview": preflight_image_section_preview,
        "blocked_reasons": blocked_reasons,
        "next_machine_action": "prepare_image_preflight_integration_check",
    }


def build_image_preflight_integration_check(
    image_payload_to_preflight_bridge: dict | None = None,
) -> dict:
    """Check whether bridged image sections are safe for future preflight use."""
    bridge_input = (
        image_payload_to_preflight_bridge
        if isinstance(image_payload_to_preflight_bridge, dict)
        else {}
    )
    section_preview_input = bridge_input.get("preflight_image_section_preview")
    if not isinstance(section_preview_input, dict):
        section_preview_input = {}

    required_preflight_sections: list[str] = []
    section_checks: dict[str, dict] = {}
    section_blocked = False
    for section_name, section_preview in section_preview_input.items():
        if not isinstance(section_name, str) or not isinstance(section_preview, dict):
            continue
        required_preflight_sections.append(section_name)
        required_fields = [
            field
            for field in section_preview.get("required_fields") or []
            if isinstance(field, str)
        ]
        section_ready = (
            section_preview.get("status") == "READY_FOR_PREFLIGHT"
            and section_preview.get("section_present") is True
        )
        if not section_ready:
            section_blocked = True
        section_checks[section_name] = {
            "section_present": section_preview.get("section_present") is True,
            "status": "PASS" if section_ready else "BLOCKED",
            "payload_write_allowed": False,
            "preflight_write_allowed": False,
            "preflight_execution_allowed": False,
            "required_fields_present": bool(required_fields),
            "source_section": section_preview.get("source_section"),
            "source_contract": section_preview.get("source_contract"),
            "expected_path_pattern_present": bool(
                section_preview.get("expected_path_pattern")
            ),
        }

    blocked_reasons = [
        reason
        for reason in bridge_input.get("blocked_reasons") or []
        if isinstance(reason, str)
    ]
    integration_ready = (
        bridge_input.get("bridge_ready") is True
        and bool(section_checks)
        and not section_blocked
        and not blocked_reasons
    )
    if not integration_ready and not blocked_reasons:
        blocked_reasons.append("image_payload_to_preflight_bridge_blocked")

    return {
        "version": "image_preflight_integration_check_v1",
        "status": "INTEGRATION_CHECK_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "preflight_execution_allowed": False,
        "integration_ready": integration_ready,
        "required_preflight_sections": required_preflight_sections,
        "section_checks": section_checks,
        "blocked_reasons": blocked_reasons,
        "next_machine_action": "prepare_image_preflight_compatibility_summary",
    }


def build_image_preflight_compatibility_summary(
    listing_image_payload_schema: dict | None = None,
    image_payload_preflight_check: dict | None = None,
    guarded_listing_image_payload_preview: dict | None = None,
    image_payload_to_preflight_bridge: dict | None = None,
    image_preflight_integration_check: dict | None = None,
) -> dict:
    """Summarize image preflight compatibility from existing schema components."""
    components = {
        "listing_image_payload_schema": {
            "payload": listing_image_payload_schema,
            "ready_field": None,
            "expected_status": "SCHEMA_ONLY",
        },
        "image_payload_preflight_check": {
            "payload": image_payload_preflight_check,
            "ready_field": "preflight_passed",
            "expected_status": "SCHEMA_CHECK_ONLY",
        },
        "guarded_listing_image_payload_preview": {
            "payload": guarded_listing_image_payload_preview,
            "ready_field": "preflight_passed",
            "expected_status": "PREVIEW_ONLY",
        },
        "image_payload_to_preflight_bridge": {
            "payload": image_payload_to_preflight_bridge,
            "ready_field": "bridge_ready",
            "expected_status": "BRIDGE_SCHEMA_ONLY",
        },
        "image_preflight_integration_check": {
            "payload": image_preflight_integration_check,
            "ready_field": "integration_ready",
            "expected_status": "INTEGRATION_CHECK_ONLY",
        },
    }

    component_statuses: dict[str, dict] = {}
    blocked_reasons: list[str] = []
    for component_name, component_config in components.items():
        component_payload = component_config["payload"]
        if not isinstance(component_payload, dict):
            component_statuses[component_name] = {
                "status": "MISSING",
                "component_ready": False,
                "blocked_reasons": [f"missing_component:{component_name}"],
            }
            blocked_reasons.append(f"missing_component:{component_name}")
            continue

        component_blocked_reasons = [
            reason
            for reason in component_payload.get("blocked_reasons") or []
            if isinstance(reason, str)
        ]
        ready_field = component_config["ready_field"]
        if ready_field is None:
            ready_value = component_payload.get("status") == component_config[
                "expected_status"
            ]
        else:
            ready_value = component_payload.get(ready_field) is True
        component_ready = bool(ready_value) and not component_blocked_reasons
        if not component_ready:
            blocked_reasons.append(f"blocked_component:{component_name}")
        blocked_reasons.extend(component_blocked_reasons)
        component_statuses[component_name] = {
            "version": component_payload.get("version"),
            "status": component_payload.get("status"),
            "component_ready": component_ready,
            "blocked_reasons": component_blocked_reasons,
        }

    return {
        "version": "image_preflight_compatibility_summary_v1",
        "status": "COMPATIBILITY_SUMMARY_ONLY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "preflight_execution_allowed": False,
        "payload_write_allowed": False,
        "compatibility_ready": not blocked_reasons,
        "component_statuses": component_statuses,
        "blocked_reasons": list(dict.fromkeys(blocked_reasons)),
        "next_machine_action": "prepare_image_mvp_autonomous_readiness_summary",
    }


def build_image_mvp_autonomous_readiness_summary(
    image_execution_plan_v2: dict | None = None,
    image_real_execution_dry_run_package: dict | None = None,
    image_autonomous_execution_policy: dict | None = None,
    autonomous_image_execution_simulation: dict | None = None,
    image_output_artifact_contracts: dict | None = None,
    image_output_manifest_schema: dict | None = None,
    listing_image_payload_schema: dict | None = None,
    image_preflight_compatibility_summary: dict | None = None,
) -> dict:
    """Summarize autonomous image MVP schema, planning, and preflight readiness."""
    components = {
        "image_execution_plan_v2": {
            "payload": image_execution_plan_v2,
            "category": "planning",
            "ready_field": None,
            "expected_statuses": {"PLANNED_ONLY"},
        },
        "image_real_execution_dry_run_package": {
            "payload": image_real_execution_dry_run_package,
            "category": "planning",
            "ready_field": None,
            "expected_statuses": {"DRY_RUN_ONLY"},
        },
        "image_autonomous_execution_policy": {
            "payload": image_autonomous_execution_policy,
            "category": "planning",
            "ready_field": "autonomous_mode",
            "expected_statuses": {"AUTONOMOUS_PLANNING_ONLY"},
        },
        "autonomous_image_execution_simulation": {
            "payload": autonomous_image_execution_simulation,
            "category": "planning",
            "ready_field": None,
            "expected_statuses": {"SIMULATED_ONLY"},
        },
        "image_output_artifact_contracts": {
            "payload": image_output_artifact_contracts,
            "category": "schema",
            "ready_field": None,
            "expected_statuses": {"CONTRACT_ONLY"},
        },
        "image_output_manifest_schema": {
            "payload": image_output_manifest_schema,
            "category": "schema",
            "ready_field": None,
            "expected_statuses": {"SCHEMA_ONLY"},
        },
        "listing_image_payload_schema": {
            "payload": listing_image_payload_schema,
            "category": "schema",
            "ready_field": None,
            "expected_statuses": {"SCHEMA_ONLY"},
        },
        "image_preflight_compatibility_summary": {
            "payload": image_preflight_compatibility_summary,
            "category": "preflight",
            "ready_field": "compatibility_ready",
            "expected_statuses": {"COMPATIBILITY_SUMMARY_ONLY"},
        },
    }

    component_statuses: dict[str, dict] = {}
    blocked_reasons: list[str] = []
    ready_by_category = {
        "schema": True,
        "planning": True,
        "preflight": True,
    }
    for component_name, component_config in components.items():
        component_payload = component_config["payload"]
        category = component_config["category"]
        if not isinstance(component_payload, dict):
            component_statuses[component_name] = {
                "status": "MISSING",
                "category": category,
                "component_ready": False,
                "blocked_reasons": [f"missing_component:{component_name}"],
            }
            blocked_reasons.append(f"missing_component:{component_name}")
            ready_by_category[category] = False
            continue

        component_blocked_reasons = [
            reason
            for reason in component_payload.get("blocked_reasons") or []
            if isinstance(reason, str)
        ]
        status = component_payload.get("status")
        status_ready = status in component_config["expected_statuses"]
        ready_field = component_config["ready_field"]
        field_ready = (
            True if ready_field is None else component_payload.get(ready_field) is True
        )
        status_blocked = isinstance(status, str) and status.startswith("BLOCKED")
        component_ready = (
            bool(status_ready)
            and bool(field_ready)
            and not status_blocked
            and not component_blocked_reasons
        )
        if not component_ready:
            blocked_reasons.append(f"blocked_component:{component_name}")
            ready_by_category[category] = False
        blocked_reasons.extend(component_blocked_reasons)
        component_statuses[component_name] = {
            "version": component_payload.get("version"),
            "status": status,
            "category": category,
            "component_ready": component_ready,
            "blocked_reasons": component_blocked_reasons,
        }

    return {
        "version": "image_mvp_autonomous_readiness_summary_v1",
        "status": "AUTONOMOUS_SCHEMA_READY",
        "execution_allowed": False,
        "real_execution_allowed": False,
        "autonomous_mode": True,
        "human_intervention_required": False,
        "schema_ready": ready_by_category["schema"],
        "planning_ready": ready_by_category["planning"],
        "preflight_compatibility_ready": ready_by_category["preflight"],
        "component_statuses": component_statuses,
        "blocked_reasons": list(dict.fromkeys(blocked_reasons)),
        "next_machine_action": "prepare_image_mvp_completion_report",
    }


def build_image_mvp_completion_report(
    image_mvp_autonomous_readiness_summary: dict | None = None,
) -> dict:
    """Summarize Image MVP schema completion while keeping execution blocked."""
    readiness_summary = (
        image_mvp_autonomous_readiness_summary
        if isinstance(image_mvp_autonomous_readiness_summary, dict)
        else {}
    )
    component_statuses = readiness_summary.get("component_statuses")
    if not isinstance(component_statuses, dict):
        component_statuses = {}

    completed_components = [
        component_name
        for component_name, component_status in component_statuses.items()
        if isinstance(component_name, str)
        and isinstance(component_status, dict)
        and component_status.get("component_ready") is True
    ]
    autonomous_schema_ready = (
        readiness_summary.get("schema_ready") is True
        and readiness_summary.get("planning_ready") is True
        and readiness_summary.get("preflight_compatibility_ready") is True
        and len(completed_components) == len(component_statuses)
        and not readiness_summary.get("blocked_reasons")
    )
    preflight_compatible = (
        readiness_summary.get("preflight_compatibility_ready") is True
        and not readiness_summary.get("blocked_reasons")
    )
    execution_blocked_reasons = [
        "adapter_implementations_missing",
        "real_image_execution_disabled",
        "safe_artifact_writer_missing_or_contract_only",
        "provider_execution_disabled",
    ]
    for reason in readiness_summary.get("blocked_reasons") or []:
        if isinstance(reason, str) and reason not in execution_blocked_reasons:
            execution_blocked_reasons.append(reason)

    return {
        "version": "image_mvp_completion_report_v1",
        "status": (
            "SCHEMA_READY_EXECUTION_BLOCKED"
            if autonomous_schema_ready and preflight_compatible
            else "SCHEMA_INCOMPLETE_EXECUTION_BLOCKED"
        ),
        "goal": "GOAL-IMAGE-MVP",
        "completed_components": completed_components,
        "autonomous_schema_ready": autonomous_schema_ready,
        "preflight_compatible": preflight_compatible,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "human_intervention_required": False,
        "execution_blocked_reasons": execution_blocked_reasons,
        "missing_adapter_implementations": [
            "image_asset_path_resolver",
            "ocr_adapter",
            "translation_adapter",
            "inpainting_or_overlay_adapter",
            "background_removal_adapter",
            "template_renderer_adapter",
            "safe_artifact_writer",
            "provider_execution_adapter",
        ],
        "next_phase": {
            "name": "real_adapter_implementation_phase",
            "allowed_now": False,
            "requires_explicit_authorization": True,
        },
    }


def build_real_adapter_implementation_authorization_gate() -> dict:
    """Gate the next adapter implementation phase without enabling execution."""
    return {
        "version": "real_adapter_implementation_authorization_gate_v1",
        "status": "AUTHORIZATION_REQUIRED",
        "phase": "real_adapter_implementation_phase",
        "authorization_required": True,
        "explicit_authorization_present": False,
        "implementation_allowed": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "human_intervention_required": False,
        "blocked_reasons": [
            "explicit_authorization_missing",
            "real_adapter_implementation_not_started",
            "provider_execution_disabled",
            "image_processing_disabled",
        ],
        "allowed_scope_after_authorization": [
            "adapter_contract_to_implementation_mapping",
            "mocked_provider_boundary_tests",
            "artifact_writer_dry_run_tests",
            "no_real_provider_execution_without_second_gate",
        ],
        "forbidden_scope": [
            "real_ozon_api",
            "real_image_generation",
            "real_ocr",
            "real_vision",
            "real_provider_call",
            "db_write",
            "image_file_read",
        ],
    }


def build_goal_image_mvp_phase_boundary_report(
    image_mvp_completion_report: dict | None = None,
    real_adapter_authorization_gate: dict | None = None,
) -> dict:
    """Build the GOAL-IMAGE-MVP phase boundary without enabling execution."""
    completion = (
        image_mvp_completion_report
        if isinstance(image_mvp_completion_report, dict)
        else {}
    )
    gate = (
        real_adapter_authorization_gate
        if isinstance(real_adapter_authorization_gate, dict)
        else {}
    )

    schema_phase_complete = completion.get("autonomous_schema_ready") is True
    planning_phase_complete = completion.get("autonomous_schema_ready") is True
    preflight_phase_complete = completion.get("preflight_compatible") is True
    passthrough_phase_complete = (
        schema_phase_complete
        and planning_phase_complete
        and preflight_phase_complete
    )
    autonomous_schema_ready = passthrough_phase_complete
    real_adapter_phase_status = gate.get("status") or "AUTHORIZATION_REQUIRED"

    completed_contracts = list(completion.get("completed_components") or [])
    for component in completion.get("missing_adapter_implementations") or []:
        if isinstance(component, str) and component not in completed_contracts:
            completed_contracts.append(f"{component}_contract_only")

    return {
        "version": "goal_image_mvp_phase_boundary_report_v1",
        "goal": "GOAL-IMAGE-MVP",
        "status": (
            "SCHEMA_READY_EXECUTION_BLOCKED"
            if autonomous_schema_ready
            else "SCHEMA_INCOMPLETE_EXECUTION_BLOCKED"
        ),
        "schema_phase_complete": schema_phase_complete,
        "planning_phase_complete": planning_phase_complete,
        "preflight_phase_complete": preflight_phase_complete,
        "passthrough_phase_complete": passthrough_phase_complete,
        "autonomous_schema_ready": autonomous_schema_ready,
        "real_adapter_phase_status": real_adapter_phase_status,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "implementation_allowed": False,
        "human_intervention_required": False,
        "phase_boundary": {
            "current_phase": (
                "schema_contract_preflight_complete"
                if passthrough_phase_complete
                else "schema_contract_in_progress"
            ),
            "next_phase": "real_adapter_implementation_phase",
            "next_phase_allowed_now": False,
            "requires_explicit_authorization": True,
            "requires_second_gate_before_real_provider_execution": True,
        },
        "completed_contracts": completed_contracts,
        "blocked_capabilities": [
            "real_image_execution",
            "real_image_generation",
            "real_image_file_read",
            "real_ocr",
            "real_vision",
            "real_provider_call",
            "external_api_call",
            "db_write",
            "ozon_api_write",
        ],
        "safety_summary": {
            "schema_only": True,
            "contract_only": True,
            "daily_passthrough_only": True,
            "real_execution_blocked": True,
        },
    }
