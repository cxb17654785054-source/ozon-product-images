from app.services.ozon_table_upload_adapter import adapt_lp7_table_upload_row


REJECTED_CATEGORY_ID = 17028968
REJECTED_TYPE_ID = 95238


def _lp7_facts(**overrides):
    facts = {
        "family_id": "FM-004",
        "family_key": "игрушка_собак",
        "offer_id": "PLATFORM-7",
        "name": "игрушка для собак, 14 x 5 x 5 см",
        "brand": "Нет бренда",
        "description_category_id": 18000002,
        "type_id": 180001,
        "type_name": "Игрушка для собак",
        "description": "Игрушка для собак из прочного материала.",
        "primary_image": "https://example.test/main.jpg",
        "images": ["https://example.test/main.jpg", "https://example.test/side.jpg"],
        "width": 6,
        "height": 6,
        "depth": 14,
        "weight": 42,
        "price": "503",
        "stock": 10,
        "warehouse_id": 123,
    }
    facts.update(overrides)
    return facts


def _official_template():
    return {
        "template_file_name": "fm004_dog_toy_official.xlsx",
        "sheet_name": "Products",
        "columns": [
            {"header": "Артикул", "source": "offer_id", "required": True},
            {"header": "Название товара", "source": "name", "required": True},
            {"header": "Бренд", "source": "brand", "required": True},
            {"header": "Тип", "source": "type_name", "required": True},
            {"header": "Описание", "source": "description", "required": True},
            {"header": "Ссылка на главное фото", "source": "primary_image", "required": True},
            {"header": "Ссылки на фото", "source": "images", "required": False},
            {"header": "Вес, г", "source": "weight", "required": True},
            {"header": "Ширина, см", "source": "width", "required": True},
            {"header": "Высота, см", "source": "height", "required": True},
            {"header": "Глубина, см", "source": "depth", "required": True},
        ],
    }


def test_missing_official_template_blocks_without_guessing_fields():
    result = adapt_lp7_table_upload_row(_lp7_facts(), official_template=None)

    assert result["status"] == "blocked"
    assert result["blockers"] == ["official_template_missing"]
    assert result["template_row"] == {}
    assert result["manual_confirmation_fields"] == ["official_xls_template"]
    assert result["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "final_upload_performed": False,
    }


def test_adapter_accepts_only_lp7_dog_toy_family():
    result = adapt_lp7_table_upload_row(
        _lp7_facts(family_id="FM-999", family_key="кошек_игрушка"),
        official_template=_official_template(),
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["unsupported_family"]
    assert result["template_row"] == {}


def test_rejected_category_type_pair_blocks_before_row_generation():
    result = adapt_lp7_table_upload_row(
        _lp7_facts(description_category_id=REJECTED_CATEGORY_ID, type_id=REJECTED_TYPE_ID),
        official_template=_official_template(),
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["category_type_pair_rejected_by_ozon_import"]
    assert result["rejected_pair"] == {
        "description_category_id": REJECTED_CATEGORY_ID,
        "type_id": REJECTED_TYPE_ID,
        "error_code": "description_category_has_no_description_type",
    }


def test_template_row_preserves_russian_brand_and_excludes_write_sensitive_fields():
    result = adapt_lp7_table_upload_row(_lp7_facts(), official_template=_official_template())

    assert result["status"] == "draft_ready"
    assert result["family_id"] == "FM-004"
    assert result["family_key"] == "игрушка_собак"
    assert result["template_row"]["Бренд"] == "Нет бренда"
    assert result["template_row"]["Название товара"] == "игрушка для собак, 14 x 5 x 5 см"
    assert result["template_row"]["Ссылки на фото"] == "https://example.test/main.jpg | https://example.test/side.jpg"
    assert "price" not in result["template_row"]
    assert "stock" not in result["template_row"]
    assert "warehouse_id" not in result["template_row"]
    assert result["manual_confirmation_fields"] == ["price"]
    assert result["safety_flags"]["price_write_performed"] is False
    assert result["safety_flags"]["stock_write_performed"] is False
    assert result["safety_flags"]["warehouse_write_performed"] is False
