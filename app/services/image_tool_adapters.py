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
