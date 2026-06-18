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
