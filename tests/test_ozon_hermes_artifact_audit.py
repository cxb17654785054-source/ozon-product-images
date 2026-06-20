from pathlib import Path

from app.services.ozon_hermes_artifact_audit import audit_hermes_upload_artifacts


def test_current_hermes_placeholders_are_blocked_until_real_backend_evidence_exists():
    result = audit_hermes_upload_artifacts(Path("."))

    assert result["status"] == "blocked"
    assert result["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "final_upload_performed": False,
    }
    assert result["template_file_count"] == 0
    assert "hermes_backend_exploration_missing_evidence" in result["blockers"]
    assert "official_xls_template_missing" in result["blockers"]
    assert result["artifacts"]["seller_backend_category_exploration"]["status"] == "missing_evidence"
    assert result["artifacts"]["xls_template_field_map"]["status"] == "missing_evidence"
    assert result["rejected_pair"] == {
        "description_category_id": 17028968,
        "type_id": 95238,
        "error_code": "description_category_has_no_description_type",
    }


def test_audit_rejects_template_claim_when_template_directory_is_empty(tmp_path):
    research_dir = tmp_path / "data" / "research"
    templates_dir = tmp_path / "data" / "ozon_templates"
    research_dir.mkdir(parents=True)
    templates_dir.mkdir(parents=True)

    _write_required_artifacts(
        research_dir,
        xls_text=(
            "# LP-7 Official XLS Template Field Map\n\n"
            "## Wiki Prework\n"
            "- `wiki/projects/ozon/skills/lp7-category-type-blocker.md`\n"
            "- `wiki/references/global-help-ozon-com-en-products-upload-upload-types-online-sheets-192d85f005.md`\n\n"
            "## 模板状态\n"
            "- 模板文件名：fm004_dog_toy.xlsx\n"
            "- sheet 名：Products\n"
            "- 必填列：Артикул, Бренд\n"
            "- brand 字段如何填 `Нет бренда`：填 Нет бренда\n\n"
            "## 安全边界\n"
            "- 不提交商品。\n"
            "- 不读取或暴露 cookie、token、localStorage、API key。\n"
        ),
    )

    result = audit_hermes_upload_artifacts(tmp_path)

    assert result["status"] == "blocked"
    assert result["template_file_count"] == 0
    assert "xls_template_claim_without_file" in result["blockers"]


def test_audit_rejects_rejected_pair_as_positive_candidate(tmp_path):
    research_dir = tmp_path / "data" / "research"
    templates_dir = tmp_path / "data" / "ozon_templates"
    research_dir.mkdir(parents=True)
    templates_dir.mkdir(parents=True)
    (templates_dir / "fm004_dog_toy.xlsx").write_bytes(b"placeholder")

    _write_required_artifacts(
        research_dir,
        backend_text=(
            "# LP-7 Seller Backend Category Exploration\n\n"
            "## Wiki Prework\n"
            "- `wiki/projects/ozon/ozon.md`\n"
            "- `wiki/projects/ozon/skills/lp7-category-type-blocker.md`\n\n"
            "## 后台记录\n"
            "- 后台看到的类目路径：Products -> Add products -> Via template -> Pet toys\n"
            "- 页面字段名称：Type, Brand\n"
            "- 是否出现 type/description type 选择：Type appeared\n"
            "- 必填字段：Артикул, Бренд\n"
            "- 是否出现动态校验错误：无\n"
            "- 是否能下载模板：能\n"
            "- 截图或页面路径说明：seller.ozon.ru/app/products/add\n"
            "- 正向候选：description_category_id=17028968, type_id=95238\n\n"
            "## 安全边界\n"
            "- 不提交商品。\n"
            "- 不改价格。\n"
            "- 不改库存。\n"
            "- 不改仓库。\n"
            "- 不读取、复制、打印 cookie、token、localStorage、API key。\n"
        ),
    )

    result = audit_hermes_upload_artifacts(tmp_path)

    assert result["status"] == "blocked"
    assert "rejected_pair_used_as_candidate" in result["blockers"]


def test_audit_requires_hermes_wiki_decision_sections(tmp_path):
    research_dir = tmp_path / "data" / "research"
    templates_dir = tmp_path / "data" / "ozon_templates"
    research_dir.mkdir(parents=True)
    templates_dir.mkdir(parents=True)
    (templates_dir / "fm004_dog_toy.xlsx").write_bytes(b"placeholder")

    _write_required_artifacts(
        research_dir,
        backend_text=(
            "# LP-7 Seller Backend Category Exploration\n\n"
            "## Wiki Prework\n"
            "- `wiki/projects/ozon/ozon.md`\n"
            "- `wiki/projects/ozon/skills/lp7-category-type-blocker.md`\n\n"
            "## 后台记录\n"
            "- 后台看到的类目路径：Products -> Add products -> Via template -> Pet toys\n"
            "- 页面字段名称：Type, Brand\n"
            "- 是否出现 type/description type 选择：Type appeared\n"
            "- 必填字段：Артикул, Бренд\n"
            "- 是否出现动态校验错误：无\n"
            "- 是否能下载模板：能\n"
            "- 截图或页面路径说明：seller.ozon.ru/app/products/import/file\n\n"
            "## 安全边界\n"
            "- 不提交商品。\n"
            "- 不改价格。\n"
            "- 不改库存。\n"
            "- 不改仓库。\n"
            "- 不读取、复制、打印 cookie、token、localStorage、API key。\n"
        ),
    )

    result = audit_hermes_upload_artifacts(tmp_path)

    assert result["status"] == "blocked"
    assert "wiki_adopted_conclusions_missing" in result["blockers"]
    assert "wiki_conflict_review_missing" in result["blockers"]


def _write_required_artifacts(
    research_dir: Path,
    *,
    backend_text: str | None = None,
    xls_text: str | None = None,
) -> None:
    (research_dir / "ozon_upload_methods_hermes.md").write_text(
        "# Ozon Upload Methods\n\n"
        "## Wiki Prework\n"
        "- `wiki/projects/ozon/ozon.md`\n"
        "- `wiki/projects/ozon/skills/lp7-category-type-blocker.md`\n\n"
        "## 采用旧结论\n"
        "- `17028968/95238` 是 rejected pair。\n\n"
        "## 过期、冲突或需 Codex 判断\n"
        "- 旧 API 写入主线已暂停。\n\n"
        "## Online Table\n"
        "Online Table supports backend validation.\n\n"
        "## XLS 模板\n"
        "Official XLS is useful after download.\n\n"
        "## 复制商品\n"
        "Only same-family valid products.\n\n"
        "## 后台手动创建商品\n"
        "Read-only exploration only.\n\n"
        "## 安全边界\n"
        "- 不发布商品。\n"
        "- 不提交商品。\n"
        "- 不读取 cookie、token、localStorage、API key。\n",
        encoding="utf-8",
    )
    (research_dir / "lp7_seller_backend_category_exploration_hermes.md").write_text(
        backend_text
        or (
            "# LP-7 Seller Backend Category Exploration\n\n"
            "状态：未完成\n\n"
            "## Wiki Prework\n"
            "- `wiki/projects/ozon/ozon.md`\n"
            "- `wiki/projects/ozon/skills/lp7-category-type-blocker.md`\n\n"
            "## 采用旧结论\n"
            "- LP-7 仍 blocked。\n\n"
            "## 过期、冲突或需 Codex 判断\n"
            "- Seller UI 只做冷启动校准。\n\n"
            "## 待 Hermes 记录\n"
            "- 后台看到的类目路径：未收集。\n"
            "- 截图或页面路径说明：未收集。\n\n"
            "## 安全边界\n"
            "- 不提交商品。\n"
            "- 不改价格。\n"
            "- 不改库存。\n"
            "- 不改仓库。\n"
            "- 不读取、复制、打印 cookie、token、localStorage、API key。\n"
        ),
        encoding="utf-8",
    )
    (research_dir / "lp7_xls_template_field_map_hermes.md").write_text(
        xls_text
        or (
            "# LP-7 Official XLS Template Field Map\n\n"
            "状态：未完成，未取得官方 XLS 模板。\n\n"
            "## Wiki Prework\n"
            "- `wiki/projects/ozon/skills/lp7-category-type-blocker.md`\n\n"
            "## 采用旧结论\n"
            "- 官方 XLS 未取得前禁止造模板。\n\n"
            "## 过期、冲突或需 Codex 判断\n"
            "- 模板字段必须等 Codex 审核。\n\n"
            "## 模板状态\n"
            "- 模板文件名：未取得。\n"
            "- sheet 名：未取得。\n"
            "- 必填列：未取得。\n\n"
            "## 安全边界\n"
            "- 不提交商品。\n"
            "- 不读取或暴露 cookie、token、localStorage、API key。\n"
        ),
        encoding="utf-8",
    )
