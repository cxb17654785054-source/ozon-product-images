import json
import sqlite3
from pathlib import Path

from tools.import_semiauto_new_candidates import import_semiauto_new_candidates


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _candidate(slot: int) -> dict:
    return {
        "slot": slot,
        "target_keyword_ru": "игрушка кормушка для кошек",
        "name": f"1688 candidate {slot}",
        "category": "pet feeder toy",
        "price_cny": 12.5 + slot,
        "weight_g": 300 + slot,
        "length_cm": 10,
        "width_cm": 8,
        "height_cm": 6,
        "supplier": f"supplier {slot}",
        "url_1688": f"https://detail.1688.com/offer/{slot}.html",
        "main_image": f"https://img.1688.com/{slot}.jpg",
        "images": [f"https://img.1688.com/{slot}.jpg"],
        "description": "real supplier facts only",
        "sales_count": 100,
        "sku_options": ["default"],
        "sku_prices": [12.5 + slot],
        "sku_weights": [300 + slot],
    }


def test_import_stops_without_db_write_when_validation_is_blocked(tmp_path):
    input_path = tmp_path / "input.json"
    validation_path = tmp_path / "validation.json"
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "import_report.json"
    _write_json(input_path, {"candidates": [_candidate(1)]})
    _write_json(validation_path, {"status": "blocked"})

    report = import_semiauto_new_candidates(input_path, validation_path, db_path, output_path)

    assert report["status"] == "blocked_by_validation"
    assert report["db_write_performed"] is False
    assert report["inserted_count"] == 0
    assert not db_path.exists()


def test_import_inserts_validated_candidates_idempotently(tmp_path):
    input_path = tmp_path / "input.json"
    validation_path = tmp_path / "validation.json"
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "import_report.json"
    candidates = [_candidate(slot) for slot in range(1, 13)]
    _write_json(input_path, {"candidates": candidates})
    _write_json(validation_path, {"status": "ready_for_local_import"})

    first_report = import_semiauto_new_candidates(input_path, validation_path, db_path, output_path)
    second_report = import_semiauto_new_candidates(input_path, validation_path, db_path, output_path)

    assert first_report["status"] == "imported"
    assert first_report["db_write_performed"] is True
    assert first_report["inserted_count"] == 12
    assert second_report["status"] == "already_imported"
    assert second_report["db_write_performed"] is False
    assert second_report["skipped_existing_count"] == 12
    with sqlite3.connect(db_path) as con:
        count = con.execute("select count(*) from collected_products").fetchone()[0]
        rows = con.execute("select keyword_ru, pipeline_result from collected_products order by id").fetchall()
    assert count == 12
    assert rows[0][0] == "игрушка кормушка для кошек"
    assert "semiauto_new_candidate_input" in rows[0][1]
