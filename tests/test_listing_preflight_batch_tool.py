import json

from tools.run_listing_preflight_batch import run_listing_preflight_batch


def test_batch_preflight_writes_per_product_reports_for_blocked_and_ready_products(tmp_path):
    output_dir = tmp_path / "listing_preflight"
    report = run_listing_preflight_batch(
        product_ids=[5, 7],
        db_path="data/ozon.db",
        output_dir=output_dir,
    )

    assert report["product_count"] == 2
    assert report["ozon_write_performed"] is False
    assert report["price_write_performed"] is False
    assert report["stock_write_performed"] is False
    assert report["warehouse_write_performed"] is False
    assert len(report["items"]) == 2
    assert any(item["blockers"] for item in report["items"])
    for item in report["items"]:
        run_dir = output_dir / item["run_id"]
        preflight_report = json.loads((run_dir / "preflight_report.json").read_text(encoding="utf-8"))
        assert preflight_report["product_id"] == item["product_id"]
        assert preflight_report["ozon_write_performed"] is False
        assert preflight_report["stock_write_performed"] is False
