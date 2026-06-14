"""Build a read-only broad pet-supplies remap report for FM-004."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DEFAULT_CANDIDATE_REPORT = Path(
    "data/listing_preflight/LP-7-20260603121221/pet_category_type_candidates_read_only.json"
)
DEFAULT_ROUTING_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_family_routing_report.json"
)
DEFAULT_OUTPUT = Path("data/research/fm004_pet_supplies_broad_remap_report_read_only.json")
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
    "account_write_performed": False,
    "final_upload_performed": False,
    "mapping_write_performed": False,
    "api_key_or_cookie_read": False,
    "seller_backend_browsed": False,
}
REQUIRED_EVIDENCE = [
    "official_xls_template_or_online_table_dynamic_validation",
    "attribute_fillability_check",
    "human_review_before_family_mapping_reuse",
]
FALSE_CLASS_TERMS = (
    "шампун",
    "средство",
    "корм",
    "лакомств",
    "лежак",
    "одежд",
    "обув",
    "ветаптек",
    "прокладк",
    "лоток",
    "груминг",
    "аквариум",
    "ремень безопасности",
    "шлейк",
    "ошейник",
    "поводк",
    "адресник",
    "привяз",
    "вольер",
    "туалет",
    "стерилизатор",
    "гриндер",
    "клещ",
    "когтеточ",
    "ферма",
    "переноск",
    "тоннель",
    "тренажер",
    "кошек",
    "мыть",
    "антилай",
    "будк",
)
PLAUSIBLE_TERMS = (
    "дрессиров",
    "собак",
    "игруш",
    "адресник",
    "аксессуар",
    "привяз",
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _as_int(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _pair(candidate: dict[str, Any]) -> dict[str, int | None]:
    return {
        "description_category_id": _as_int(candidate.get("description_category_id")),
        "type_id": _as_int(candidate.get("type_id")),
    }


def _is_rejected_pair(candidate: dict[str, Any]) -> bool:
    pair = _pair(candidate)
    return (
        pair["description_category_id"] == REJECTED_PAIR["description_category_id"]
        and pair["type_id"] == REJECTED_PAIR["type_id"]
    )


def _list_values(candidate: dict[str, Any], key: str) -> list[str]:
    values = candidate.get(key) or []
    if not isinstance(values, list):
        return []
    return [str(value) for value in values]


def _text_blob(candidate: dict[str, Any]) -> str:
    values: list[str] = []
    for key in ("type_name", "category_name"):
        if candidate.get(key):
            values.append(str(candidate[key]))
    for key in ("category_path", "full_path"):
        values.extend(_list_values(candidate, key))
    return " ".join(values).lower()


def _category_id_source(candidate: dict[str, Any]) -> str | None:
    validation = candidate.get("category_type_validation") or {}
    if not isinstance(validation, dict):
        validation = {}
    return candidate.get("category_id_source") or validation.get("category_id_source")


def _import_risk_reasons(candidate: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    validation = candidate.get("category_type_validation") or {}
    if not isinstance(validation, dict):
        validation = {}
    if _category_id_source(candidate) == "inherited_parent":
        reasons.append("category_id_inherited_from_parent_node")
    if validation.get("import_safety_error_code"):
        reasons.append(str(validation["import_safety_error_code"]))
    if validation.get("error_code"):
        reasons.append(str(validation["error_code"]))
    if validation.get("ozon_error_code"):
        reasons.append(str(validation["ozon_error_code"]))
    if candidate.get("pair_safe_for_import") is False or validation.get("pair_safe_for_import") is False:
        reasons.append("pair_not_safe_for_import")
    if _is_rejected_pair(candidate):
        reasons.append(str(REJECTED_PAIR["error_code"]))
    for key in ("semantic_flags", "selection_flags"):
        for value in _list_values(candidate, key):
            if value.startswith("blocked:"):
                reasons.append(value.removeprefix("blocked:"))
    return list(dict.fromkeys(reasons))


def _fact_fit_reasons(candidate: dict[str, Any], product_fact_profile: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    blob = _text_blob(candidate)
    if product_fact_profile.get("has_pet_toy_evidence"):
        reasons.append("product_family_has_pet_toy_evidence")
    if product_fact_profile.get("has_training_evidence"):
        reasons.append("product_family_has_training_evidence")
    allowed_terms = PLAUSIBLE_TERMS
    if not product_fact_profile.get("has_training_evidence"):
        allowed_terms = tuple(term for term in PLAUSIBLE_TERMS if term != "дрессиров")
    for term in allowed_terms:
        if term in blob:
            reasons.append(f"candidate_term:{term}")
    return list(dict.fromkeys(reasons))


def _misleading_risk_reasons(candidate: dict[str, Any]) -> list[str]:
    blob = _text_blob(candidate)
    reasons = [f"false_class_term:{term}" for term in FALSE_CLASS_TERMS if term in blob]
    for value in _list_values(candidate, "selection_flags"):
        if value == "blocked:generic_animal_type_without_direct_product_fact":
            reasons.append("generic_animal_type_without_direct_product_fact")
        elif value.startswith("blocked:"):
            reasons.append(value.removeprefix("blocked:"))
    return list(dict.fromkeys(reasons))


def _attribute_fillability(candidate: dict[str, Any]) -> dict[str, Any]:
    probe = candidate.get("attribute_probe") or {}
    if not isinstance(probe, dict):
        probe = {}
    return {
        "attribute_probe_success": bool(probe.get("success")),
        "attribute_count": int(probe.get("attribute_count") or 0),
        "required_attribute_count": int(probe.get("required_attribute_count") or 0),
    }


def _candidate_brief(candidate: dict[str, Any], product_fact_profile: dict[str, Any]) -> dict[str, Any]:
    pair = _pair(candidate)
    import_risk_reasons = _import_risk_reasons(candidate)
    misleading_risk_reasons = _misleading_risk_reasons(candidate)
    fact_fit_reasons = _fact_fit_reasons(candidate, product_fact_profile)
    attribute_fillability = _attribute_fillability(candidate)
    return {
        "description_category_id": pair["description_category_id"],
        "type_id": pair["type_id"],
        "type_name": candidate.get("type_name"),
        "category_path": candidate.get("category_path") or [],
        "category_id_source": _category_id_source(candidate),
        "pair_safe_for_import": bool(candidate.get("pair_safe_for_import")),
        "fact_fit_reasons": fact_fit_reasons,
        "misleading_risk_reasons": misleading_risk_reasons,
        "import_risk_reasons": import_risk_reasons,
        "attribute_fillability": attribute_fillability,
        "auto_promote_allowed": False,
        "required_evidence": REQUIRED_EVIDENCE,
    }


def _is_plausible_validation_candidate(brief: dict[str, Any]) -> bool:
    if not brief["description_category_id"] or not brief["type_id"]:
        return False
    if not brief["attribute_fillability"]["attribute_probe_success"]:
        return False
    if brief["misleading_risk_reasons"]:
        return False
    if str(REJECTED_PAIR["error_code"]) in brief["import_risk_reasons"]:
        return False
    if "description_category_has_no_description_type" in brief["import_risk_reasons"]:
        return False
    return bool(brief["fact_fit_reasons"])


def _bucket_candidates(
    candidates: list[dict[str, Any]], product_fact_profile: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    buckets: dict[str, list[dict[str, Any]]] = {
        "safe_remap_candidate": [],
        "needs_template_validation": [],
        "reject_remap_candidate": [],
    }
    for candidate in candidates:
        brief = _candidate_brief(candidate, product_fact_profile)
        if _is_rejected_pair(candidate) or brief["misleading_risk_reasons"]:
            buckets["reject_remap_candidate"].append(brief)
        elif brief["pair_safe_for_import"] and not brief["import_risk_reasons"] and _is_plausible_validation_candidate(brief):
            buckets["safe_remap_candidate"].append(brief)
        elif _is_plausible_validation_candidate(brief):
            buckets["needs_template_validation"].append(brief)
        else:
            buckets["reject_remap_candidate"].append(brief)
    return buckets


def _sort_bucket(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        items,
        key=lambda item: (
            -int("candidate_term:собак" in item["fact_fit_reasons"]),
            -int("candidate_term:дрессиров" in item["fact_fit_reasons"]),
            -int(item["attribute_fillability"]["required_attribute_count"]),
            str(item.get("type_name") or ""),
        ),
    )


def _family_coverage(routing_report: dict[str, Any]) -> dict[str, Any]:
    queue = routing_report.get("family_review_queue") or []
    if isinstance(queue, list) and queue:
        first = queue[0] if isinstance(queue[0], dict) else {}
        product_ids = first.get("affected_product_ids") or []
        return {
            "family_id": "FM-004",
            "family_key": first.get("family_key") or "игрушка_собак",
            "affected_product_ids": sorted(int(item) for item in product_ids),
        }
    return {"family_id": "FM-004", "family_key": "игрушка_собак", "affected_product_ids": [7, 8]}


def _product_fact_gaps(routing_report: dict[str, Any]) -> list[dict[str, Any]]:
    queue = routing_report.get("product_fact_repair_queue") or []
    if not isinstance(queue, list):
        return []
    gaps: list[dict[str, Any]] = []
    for item in queue:
        if not isinstance(item, dict):
            continue
        gaps.append(
            {
                "product_id": int(item["product_id"]),
                "missing_facts": [str(value) for value in item.get("missing_facts", [])],
            }
        )
    return gaps


def build_broad_remap_report(
    candidate_report_path: Path = DEFAULT_CANDIDATE_REPORT,
    routing_report_path: Path = DEFAULT_ROUTING_REPORT,
    output_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    candidate_report = _load_json(candidate_report_path)
    routing_report = _load_json(routing_report_path)
    candidates = candidate_report.get("candidates") or []
    candidates = [candidate for candidate in candidates if isinstance(candidate, dict)]
    product_fact_profile = candidate_report.get("product_fact_profile") or {}
    if not isinstance(product_fact_profile, dict):
        product_fact_profile = {}

    buckets = _bucket_candidates(candidates, product_fact_profile)
    buckets = {key: _sort_bucket(value) for key, value in buckets.items()}
    bucket_counts = {key: len(value) for key, value in buckets.items()}
    status = "blocked"
    if bucket_counts["safe_remap_candidate"] > 0:
        status = "safe_candidate_requires_human_confirmation"
    elif bucket_counts["needs_template_validation"] > 0:
        status = "needs_template_validation"

    report = {
        "success": True,
        "status": status,
        "generated_at": _utc_now(),
        "read_only": True,
        "family_id": "FM-004",
        "family_key": "игрушка_собак",
        "strategy": "broad_pet_supplies_remap_without_auto_promotion",
        "candidate_source_file": str(candidate_report_path),
        "routing_source_file": str(routing_report_path),
        "candidate_count": len(candidates),
        "rejected_pair": REJECTED_PAIR,
        "family_coverage": _family_coverage(routing_report),
        "product_fact_gaps": _product_fact_gaps(routing_report),
        "bucket_counts": bucket_counts,
        "buckets": buckets,
        "top_candidates": {
            "safe_remap_candidate": buckets["safe_remap_candidate"][:10],
            "needs_template_validation": buckets["needs_template_validation"][:10],
            "reject_remap_candidate": buckets["reject_remap_candidate"][:10],
        },
        "decision_rules": [
            "17028968/95238 remains forbidden after Ozon import rejection",
            "inherited_parent candidates cannot auto-promote",
            "plausible broad pet-supplies candidates require official template or Online Table validation",
            "product 8 price_fact/weight_fact/dimension_facts remain separate blockers",
        ],
        "next_action": "validate top needs_template_validation candidates with official XLS or Online Table before reuse",
        "safety_flags": SAFETY_FLAGS,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(output_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-report", type=Path, default=DEFAULT_CANDIDATE_REPORT)
    parser.add_argument("--routing-report", type=Path, default=DEFAULT_ROUTING_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build_broad_remap_report(
        candidate_report_path=args.candidate_report,
        routing_report_path=args.routing_report,
        output_path=args.output,
    )
    print(
        json.dumps(
            {"success": True, "status": report["status"], "output": str(args.output)},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
