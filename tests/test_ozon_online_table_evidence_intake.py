import json
from pathlib import Path

from app.services.ozon_online_table_evidence_intake import validate_lp7_online_table_evidence
from tools.validate_lp7_online_table_evidence_intake import build_report


REJECTED_CATEGORY_ID = 17028968
REJECTED_TYPE_ID = 95238


def _evidence(**overrides):
    data = {
        "source_type": "online_table",
        "observed_at": "2026-06-09T10:30:00Z",
        "observer": "Hermes/Kant",
        "family_id": "FM-004",
        "family_key": "игрушка_собак",
        "seller_backend_page_path": "seller.ozon.ru/app/products/import/online-table",
        "entry_name": "Products -> Add products -> Online table",
        "lp7_dog_toy_category_path": "Товары для животных -> Собаки -> Игрушки для собак",
        "visible_field_names": ["Артикул", "Название товара", "Бренд", "Тип", "Описание"],
        "required_field_names": ["Артикул", "Название товара", "Бренд", "Тип"],
        "dynamic_validation_errors": ["Заполните обязательное поле Тип"],
        "official_xls_download_entry_seen": False,
        "official_xls_template_file": "",
        "candidate_description_category_id": 18000002,
        "candidate_type_id": 180001,
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "batch_write_performed": False,
            "final_upload_performed": False,
        },
        "forbidden_data_accessed": {
            "cookie": False,
            "token": False,
            "localStorage": False,
            "session": False,
            "api_key": False,
            "password": False,
        },
        "notes": "Only visible field names and validation text were recorded.",
    }
    data.update(overrides)
    return data


def test_valid_minimal_online_table_evidence_is_accepted():
    result = validate_lp7_online_table_evidence(_evidence())

    assert result["status"] == "accepted"
    assert result["blockers"] == []
    assert result["normalized"]["family_id"] == "FM-004"
    assert result["normalized"]["family_key"] == "игрушка_собак"
    assert result["normalized"]["candidate_pair"] == {
        "description_category_id": 18000002,
        "type_id": 180001,
    }
    assert result["normalized"]["visible_field_names"] == [
        "Артикул",
        "Название товара",
        "Бренд",
        "Тип",
        "Описание",
    ]
    assert result["safety_flags"]["ozon_write_performed"] is False


def test_missing_backend_path_fields_errors_and_template_blocks_empty_evidence():
    result = validate_lp7_online_table_evidence(
        _evidence(
            seller_backend_page_path="",
            entry_name="",
            lp7_dog_toy_category_path="",
            visible_field_names=[],
            required_field_names=[],
            dynamic_validation_errors=[],
            official_xls_download_entry_seen=False,
            official_xls_template_file="",
        )
    )

    assert result["status"] == "blocked"
    assert "seller_backend_page_path_missing" in result["blockers"]
    assert "visible_field_names_missing" in result["blockers"]
    assert "dynamic_validation_or_official_xls_evidence_missing" in result["blockers"]


def test_rejected_pair_is_blocked_even_with_other_real_evidence():
    result = validate_lp7_online_table_evidence(
        _evidence(
            candidate_description_category_id=REJECTED_CATEGORY_ID,
            candidate_type_id=REJECTED_TYPE_ID,
        )
    )

    assert result["status"] == "blocked"
    assert "candidate_pair_rejected_by_ozon_import" in result["blockers"]
    assert result["rejected_pair"] == {
        "description_category_id": REJECTED_CATEGORY_ID,
        "type_id": REJECTED_TYPE_ID,
        "error_code": "description_category_has_no_description_type",
    }


def test_safety_flags_and_forbidden_secret_access_are_enforced():
    result = validate_lp7_online_table_evidence(
        _evidence(
            safety_flags={"ozon_write_performed": True},
            forbidden_data_accessed={"token": True},
            notes="Do not include token values here.",
        )
    )

    assert result["status"] == "blocked"
    assert "unsafe_flag_ozon_write_performed" in result["blockers"]
    assert "forbidden_data_access_token" in result["blockers"]
    assert "secret_term_present_in_notes" in result["blockers"]


def test_cli_report_writes_read_only_validation_report(tmp_path):
    input_path = tmp_path / "lp7_evidence.json"
    output_path = tmp_path / "lp7_report.json"
    input_path.write_text(json.dumps(_evidence(), ensure_ascii=False), encoding="utf-8")

    report = build_report(input_path=input_path, output_path=output_path)

    assert report["success"] is True
    assert report["status"] == "accepted"
    assert report["read_only"] is True
    assert report["output_path"] == str(output_path)
    assert output_path.exists()
    persisted = json.loads(output_path.read_text(encoding="utf-8"))
    assert persisted["status"] == "accepted"
