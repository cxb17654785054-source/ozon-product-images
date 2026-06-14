# -*- coding: utf-8 -*-
"""Read-only audit gate for Hermes Ozon upload research artifacts."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

REJECTED_PAIR = {
    "description_category_id": 17028968,
    "type_id": 95238,
    "error_code": "description_category_has_no_description_type",
}
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
    "final_upload_performed": False,
}
ARTIFACTS = {
    "upload_methods": Path("data/research/ozon_upload_methods_hermes.md"),
    "seller_backend_category_exploration": Path("data/research/lp7_seller_backend_category_exploration_hermes.md"),
    "xls_template_field_map": Path("data/research/lp7_xls_template_field_map_hermes.md"),
}
TEMPLATE_DIR = Path("data/ozon_templates")
REQUIRED_WIKI_PAGES = {
    "wiki/projects/ozon/ozon.md",
    "wiki/projects/ozon/skills/lp7-category-type-blocker.md",
}
SECRET_TERMS = ("cookie", "token", "localStorage", "API key")
TEMPLATE_EXTENSIONS = {".xls", ".xlsx", ".xlsm"}


def audit_hermes_upload_artifacts(project_root: Path | str = Path(".")) -> dict[str, Any]:
    """Audit Hermes upload-route artifacts without performing any external write."""
    root = Path(project_root)
    template_files = _template_files(root / TEMPLATE_DIR)
    artifacts = {
        name: _audit_artifact(root / relative_path, name, template_file_count=len(template_files))
        for name, relative_path in ARTIFACTS.items()
    }

    blockers: list[str] = []
    missing_artifacts = [name for name, artifact in artifacts.items() if not artifact["exists"]]
    if missing_artifacts:
        blockers.append("hermes_artifact_missing")

    if artifacts["seller_backend_category_exploration"]["status"] != "accepted":
        blockers.append("hermes_backend_exploration_missing_evidence")
    if artifacts["xls_template_field_map"]["status"] != "accepted":
        blockers.append("official_xls_template_missing")

    for artifact in artifacts.values():
        blockers.extend(artifact["blockers"])

    result = {
        "status": "accepted" if not blockers else "blocked",
        "blockers": _unique(blockers),
        "artifact_count": len(artifacts),
        "template_file_count": len(template_files),
        "template_files": [str(path.relative_to(root)) for path in template_files],
        "artifacts": artifacts,
        "rejected_pair": dict(REJECTED_PAIR),
        "safety_flags": dict(SAFETY_FLAGS),
        "secret_leak_detected": False,
        "read_only": True,
    }
    return result


def _audit_artifact(path: Path, artifact_name: str, *, template_file_count: int) -> dict[str, Any]:
    if not path.exists():
        return {
            "exists": False,
            "status": "missing",
            "path": str(path),
            "blockers": ["missing_artifact"],
            "wiki_pages_checked": [],
            "safety_boundary_present": False,
        }

    text = path.read_text(encoding="utf-8")
    blockers: list[str] = []
    wiki_pages = _wiki_pages_checked(text)
    if not wiki_pages:
        blockers.append("wiki_prework_missing")
    if not REQUIRED_WIKI_PAGES.intersection(wiki_pages):
        blockers.append("required_wiki_anchor_missing")
    blockers.extend(_wiki_decision_section_blockers(text))
    if not _has_safety_boundary(text):
        blockers.append("safety_boundary_missing")
    if _uses_rejected_pair_as_candidate(text):
        blockers.append("rejected_pair_used_as_candidate")

    if artifact_name == "seller_backend_category_exploration":
        blockers.extend(_backend_evidence_blockers(text))
    elif artifact_name == "xls_template_field_map":
        blockers.extend(_xls_evidence_blockers(text, template_file_count))

    status = "accepted" if not blockers and not _is_placeholder(text) else "missing_evidence"
    if status == "accepted":
        blockers = []
    return {
        "exists": True,
        "status": status,
        "path": str(path),
        "blockers": _unique(blockers),
        "wiki_pages_checked": wiki_pages,
        "safety_boundary_present": _has_safety_boundary(text),
        "mentions_rejected_pair": "17028968" in text and "95238" in text,
    }


def _wiki_pages_checked(text: str) -> list[str]:
    pages = sorted(set(re.findall(r"wiki/[A-Za-z0-9_./-]+\.md", text)))
    return pages


def _has_safety_boundary(text: str) -> bool:
    lower_text = text.lower()
    has_no_submit = any(term in text for term in ("不提交", "不发布", "不点击最终发布"))
    has_secret_boundary = all(term.lower() in lower_text for term in SECRET_TERMS)
    return has_no_submit and has_secret_boundary


def _wiki_decision_section_blockers(text: str) -> list[str]:
    blockers: list[str] = []
    if "采用旧结论" not in text and "Adopted Old Conclusions" not in text:
        blockers.append("wiki_adopted_conclusions_missing")
    if "过期、冲突或需 Codex 判断" not in text and "Stale Or Conflicting Conclusions" not in text:
        blockers.append("wiki_conflict_review_missing")
    return blockers


def _is_placeholder(text: str) -> bool:
    return any(term in text for term in ("状态：未完成", "未收集", "未取得", "等待 Hermes"))


def _backend_evidence_blockers(text: str) -> list[str]:
    blockers: list[str] = []
    if _is_placeholder(text):
        blockers.append("backend_exploration_placeholder")
    if "seller.ozon" not in text and "Products ->" not in text:
        blockers.append("seller_backend_page_path_missing")
    if "截图" not in text and "页面路径" not in text:
        blockers.append("seller_backend_visual_or_path_evidence_missing")
    return blockers


def _xls_evidence_blockers(text: str, template_file_count: int) -> list[str]:
    blockers: list[str] = []
    if template_file_count == 0:
        blockers.append("template_directory_empty")
    if _is_placeholder(text):
        blockers.append("xls_template_placeholder")
    if template_file_count == 0 and _claims_real_template(text):
        blockers.append("xls_template_claim_without_file")
    return blockers


def _claims_real_template(text: str) -> bool:
    if "未取得" in text:
        return False
    return bool(re.search(r"模板文件名[:：]\s*(?!未取得)[^\n]+\.xls", text, flags=re.IGNORECASE))


def _uses_rejected_pair_as_candidate(text: str) -> bool:
    if "17028968" not in text or "95238" not in text:
        return False
    candidate_terms = ("正向候选", "accepted_pair", "candidate_pair", "recommended_pair", "推荐 pair")
    return any(term in text for term in candidate_terms)


def _template_files(template_dir: Path) -> list[Path]:
    if not template_dir.exists():
        return []
    return sorted(path for path in template_dir.iterdir() if path.is_file() and path.suffix.lower() in TEMPLATE_EXTENSIONS)


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result
