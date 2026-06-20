import json

from tools.approve_ozon_category_family_mapping import main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _write_metadata(cache_dir):
    _write_json(
        cache_dir / "category_tree.json",
        {
            "source": "ozon_seller_api",
            "categories": [
                {
                    "description_category_id": 18000002,
                    "category_name": "Хранение вещей",
                    "types": [{"type_name": "Контейнер для хранения", "type_id": 180001}],
                }
            ],
        },
    )
    _write_json(
        cache_dir / "positive_category_type_pairs.json",
        {
            "source": "manual_positive_import_safety_evidence",
            "pairs": [
                {
                    "description_category_id": 18000002,
                    "type_id": 180001,
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "2026-06-05T08:00:00Z",
                }
            ],
        },
    )


def test_approve_family_mapping_cli_writes_local_mapping(tmp_path, capsys):
    cache_dir = tmp_path / "ozon_metadata"
    input_path = tmp_path / "approval.json"
    output_path = cache_dir / "category_family_mappings.json"
    _write_metadata(cache_dir)
    _write_json(
        input_path,
        {
            "family_key": "storage_box",
            "source_family": "storage_box",
            "description_category_id": 18000002,
            "type_id": 180001,
            "seller_ui_category_path": ["Дом и сад", "Хранение вещей"],
            "evidence_source": "seller_ui_exact_category_selection",
            "checked_at": "2026-06-05T08:00:00Z",
        },
    )

    exit_code = main(
        [
            "--input",
            str(input_path),
            "--cache-dir",
            str(cache_dir),
            "--output",
            str(output_path),
            "--write",
        ]
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    out = capsys.readouterr().out
    assert exit_code == 0
    assert '"status": "created"' in out
    assert '"ozon_write_performed": false' in out
    assert saved["mappings"][0]["family_key"] == "storage_box"
    assert saved["mappings"][0]["description_category_id"] == 18000002
