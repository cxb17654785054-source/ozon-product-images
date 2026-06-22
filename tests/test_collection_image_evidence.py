from pathlib import Path
import json

from app.models.collected_product import CollectedProduct
from app.services.collection_image_evidence import (
    apply_manual_selection_to_manifest,
    build_image_evidence_manifest,
    collect_image_candidates,
    build_manual_image_asset_manifest,
    detail_items_for_manual_selection,
    merge_manual_asset_manifest,
    run_image_evidence_vision_analysis,
    select_ai_image_candidates,
)


def test_collects_dedupes_and_classifies_detail_images_first(tmp_path: Path):
    product = CollectedProduct(
        id=42,
        name="pet feeder",
        main_image="https://cbu01.alicdn.com/img/main.jpg",
        images='["https://cbu01.alicdn.com/img/gallery.jpg"]',
        sku_images='["https://cbu01.alicdn.com/img/sku.jpg"]',
        all_images="""[
            {"url":"https://cbu01.alicdn.com/img/detail-1.jpg","source_role":"detail_image","natural_width":790,"natural_height":1800},
            {"url":"https://cbu01.alicdn.com/img/detail-1.jpg","source_role":"detail_image","natural_width":790,"natural_height":1800}
        ]""",
        api_data='{"detailEvidencePacket":{"detail_image_urls":["https://cbu01.alicdn.com/img/detail-2.jpg"]}}',
    )

    candidates = collect_image_candidates(product)
    urls = [item.url for item in candidates]

    assert urls == [
        "https://cbu01.alicdn.com/img/main.jpg",
        "https://cbu01.alicdn.com/img/gallery.jpg",
        "https://cbu01.alicdn.com/img/sku.jpg",
        "https://cbu01.alicdn.com/img/detail-1.jpg",
        "https://cbu01.alicdn.com/img/detail-2.jpg",
    ]
    assert [item.role for item in select_ai_image_candidates(candidates, max_images=2)] == ["detail", "detail"]


def test_manifest_blocks_ai_when_no_detail_images(tmp_path: Path):
    product = CollectedProduct(
        id=43,
        name="only sku",
        main_image="https://cbu01.alicdn.com/img/main.jpg",
        sku_images='["https://cbu01.alicdn.com/img/sku.jpg"]',
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=8)

    assert manifest["counts"]["detail"] == 0
    assert manifest["selected_ai_images"] == []
    assert manifest["blocker"] == "detail_images_missing"


def test_later_detail_evidence_upgrades_existing_gallery_url(tmp_path: Path):
    product = CollectedProduct(
        id=46,
        name="same url later proves detail",
        images='["https://cbu01.alicdn.com/img/shared.jpg"]',
        all_images='[{"url":"https://cbu01.alicdn.com/img/shared.jpg","source_role":"detail_image"}]',
        api_data='{"detailEvidencePacket":{"detail_image_urls":["https://cbu01.alicdn.com/img/shared.jpg"]}}',
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=8)

    assert manifest["counts"]["gallery"] == 0
    assert manifest["counts"]["detail"] == 1
    assert manifest["selected_ai_images"] == [
        {
            "url": "https://cbu01.alicdn.com/img/shared.jpg",
            "role": "detail",
            "source_field": "api_data.detailEvidencePacket.detail_image_urls",
            "local_path": "",
        }
    ]
    assert manifest["blocker"] == ""


def test_ai_selection_prefers_product_detail_images_over_tiny_page_chrome(tmp_path: Path):
    product = CollectedProduct(
        id=47,
        name="mixed detail packet",
        api_data="""{
            "detailEvidencePacket": {
                "detail_image_urls": [
                    "https://img.alicdn.com/imgextra/i3/6000000002022/O1CN-page-logo_!!6000000002022-2-gg_dtc.png",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-product-a_!!2222387482083-0-cib.jpg",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-product-b_!!2222387482083-0-cib.jpg",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-thumb_!!2222387482083-0-cib.jpg"
                ],
                "rendered_image_urls": [
                    {"url":"https://img.alicdn.com/imgextra/i3/6000000002022/O1CN-page-logo_!!6000000002022-2-gg_dtc.png","width":132,"height":36},
                    {"url":"https://cbu01.alicdn.com/img/ibank/O1CN-thumb_!!2222387482083-0-cib.jpg","width":143,"height":143}
                ]
            }
        }""",
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=2)

    assert [item["url"] for item in manifest["selected_ai_images"]] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-product-a_!!2222387482083-0-cib.jpg",
        "https://cbu01.alicdn.com/img/ibank/O1CN-product-b_!!2222387482083-0-cib.jpg",
    ]


def test_ai_selection_prefers_detail_packet_over_all_images_when_both_look_like_detail(tmp_path: Path):
    product = CollectedProduct(
        id=48,
        name="detail packet should feed ai",
        all_images="""[
            {"url":"https://cbu01.alicdn.com/img/ibank/O1CN-all-image-a_!!2222387482083-0-cib.jpg","source_role":"detail_image"},
            {"url":"https://cbu01.alicdn.com/img/ibank/O1CN-all-image-b_!!2222387482083-0-cib.jpg","source_role":"detail_image"}
        ]""",
        api_data="""{
            "detailEvidencePacket": {
                "detail_image_urls": [
                    "https://cbu01.alicdn.com/img/ibank/O1CN-packet-detail-a_!!2222387482083-0-cib.jpg",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-packet-detail-b_!!2222387482083-0-cib.jpg"
                ]
            }
        }""",
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=2)

    assert [item["source_field"] for item in manifest["selected_ai_images"]] == [
        "api_data.detailEvidencePacket.detail_image_urls",
        "api_data.detailEvidencePacket.detail_image_urls",
    ]
    assert [item["url"] for item in manifest["selected_ai_images"]] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-packet-detail-a_!!2222387482083-0-cib.jpg",
        "https://cbu01.alicdn.com/img/ibank/O1CN-packet-detail-b_!!2222387482083-0-cib.jpg",
    ]


def test_all_images_shadow_root_source_is_classified_as_detail(tmp_path: Path):
    product = CollectedProduct(
        id=52,
        name="shadow detail",
        all_images="""[
            {
                "url":"https://cbu01.alicdn.com/img/ibank/O1CN-real-shadow_!!2217608093266-0-cib.jpg",
                "source":"detail shadowRoot",
                "natural_width":790,
                "natural_height":1800
            }
        ]""",
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=1)

    assert manifest["counts"]["detail"] == 1
    assert manifest["counts"]["unknown"] == 0
    assert manifest["selected_ai_images"] == [
        {
            "url": "https://cbu01.alicdn.com/img/ibank/O1CN-real-shadow_!!2217608093266-0-cib.jpg",
            "role": "detail",
            "source_field": "all_images",
            "local_path": "",
        }
    ]


def test_ai_selection_prefers_shadow_root_detail_over_stale_detail_packet(tmp_path: Path):
    product = CollectedProduct(
        id=53,
        name="fresh shadow beats stale packet",
        all_images="""[
            {
                "url":"https://cbu01.alicdn.com/img/ibank/O1CN-shadow-a_!!2217608093266-0-cib.jpg",
                "source":"detail shadowRoot",
                "natural_width":790,
                "natural_height":1800
            },
            {
                "url":"https://cbu01.alicdn.com/img/ibank/O1CN-shadow-b_!!2217608093266-0-cib.jpg",
                "source":"detail shadowRoot",
                "natural_width":790,
                "natural_height":1600
            }
        ]""",
        api_data="""{
            "detailEvidencePacket": {
                "detail_image_urls": [
                    "https://cbu01.alicdn.com/img/ibank/O1CN-stale-a_!!2222387482083-0-cib.jpg",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-stale-b_!!2222387482083-0-cib.jpg"
                ]
            }
        }""",
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=2)

    assert [item["url"] for item in manifest["selected_ai_images"]] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-shadow-a_!!2217608093266-0-cib.jpg",
        "https://cbu01.alicdn.com/img/ibank/O1CN-shadow-b_!!2217608093266-0-cib.jpg",
    ]


def test_ai_selection_prefers_description_detail_urls_over_stale_detail_packet(tmp_path: Path):
    product = CollectedProduct(
        id=54,
        name="description detail beats stale packet",
        all_images="""[
            {
                "url":"https://cbu01.alicdn.com/img/ibank/O1CN-desc-a_!!2217608093266-0-cib.jpg",
                "source_role":"unknown_image",
                "image_role_reason":"detail_source_owner_mismatch",
                "selection_reason":"1688_description_detail_url",
                "dom_context":"description.fields.detailUrl https://itemcdn.tmall.com/1688offer/icoss869644591e8e67dcd9fb39437 详情 description"
            },
            {
                "url":"https://cbu01.alicdn.com/img/ibank/O1CN-desc-b_!!2217608093266-0-cib.jpg",
                "source_role":"unknown_image",
                "image_role_reason":"detail_source_owner_mismatch",
                "selection_reason":"1688_description_detail_url",
                "dom_context":"description.fields.detailUrl https://itemcdn.tmall.com/1688offer/icoss869644591e8e67dcd9fb39437 详情 description"
            }
        ]""",
        api_data="""{
            "detailEvidencePacket": {
                "detail_image_urls": [
                    "https://cbu01.alicdn.com/img/ibank/O1CN-stale-a_!!2222387482083-0-cib.jpg",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-stale-b_!!2222387482083-0-cib.jpg"
                ]
            }
        }""",
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=2)

    assert manifest["counts"]["detail"] == 4
    assert [item["url"] for item in manifest["selected_ai_images"]] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-desc-a_!!2217608093266-0-cib.jpg",
        "https://cbu01.alicdn.com/img/ibank/O1CN-desc-b_!!2217608093266-0-cib.jpg",
    ]


def test_ai_selection_excludes_known_tiny_detail_images_instead_of_filling_limit(tmp_path: Path):
    product = CollectedProduct(
        id=49,
        name="skip tiny detail debris",
        api_data="""{
            "detailEvidencePacket": {
                "detail_image_urls": [
                    "https://cbu01.alicdn.com/img/ibank/O1CN-real-detail_!!2222387482083-0-cib.jpg",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-cross-sell-thumb_!!2222387482083-0-cib.jpg"
                ],
                "rendered_image_urls": [
                    {"url":"https://cbu01.alicdn.com/img/ibank/O1CN-real-detail_!!2222387482083-0-cib.jpg","width":800,"height":800},
                    {"url":"https://cbu01.alicdn.com/img/ibank/O1CN-cross-sell-thumb_!!2222387482083-0-cib.jpg","width":143,"height":143}
                ]
            }
        }""",
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=8)

    assert [item["url"] for item in manifest["selected_ai_images"]] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-real-detail_!!2222387482083-0-cib.jpg",
    ]


def test_download_writes_manifest_and_records_status(tmp_path: Path):
    product = CollectedProduct(
        id=44,
        name="downloadable",
        all_images='[{"url":"https://cbu01.alicdn.com/img/detail.jpg","source_role":"detail_image"}]',
    )

    def fake_fetch(url: str) -> tuple[bytes, str]:
        return b"fake-image-bytes", "image/jpeg"

    manifest = build_image_evidence_manifest(
        product,
        tmp_path,
        download=True,
        max_ai_images=8,
        fetcher=fake_fetch,
    )

    assert manifest["items"][0]["download_status"] == "downloaded"
    assert Path(manifest["items"][0]["local_path"]).exists()


def test_manifest_keeps_all_detail_candidates_for_manual_selection(tmp_path: Path):
    product = CollectedProduct(
        id=55,
        name="many detail candidates",
        api_data="""{
            "detailEvidencePacket": {
                "detail_image_urls": [
                    "https://cbu01.alicdn.com/img/ibank/O1CN-detail-a_!!2222387482083-0-cib.jpg",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-detail-b_!!2222387482083-0-cib.jpg",
                    "https://cbu01.alicdn.com/img/ibank/O1CN-detail-c_!!2222387482083-0-cib.jpg"
                ]
            }
        }""",
    )

    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=1)

    assert [item["url"] for item in manifest["selected_ai_images"]] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-detail-a_!!2222387482083-0-cib.jpg",
    ]
    assert [item["url"] for item in manifest["manual_detail_candidates"]] == [
        "https://cbu01.alicdn.com/img/ibank/O1CN-detail-a_!!2222387482083-0-cib.jpg",
        "https://cbu01.alicdn.com/img/ibank/O1CN-detail-b_!!2222387482083-0-cib.jpg",
        "https://cbu01.alicdn.com/img/ibank/O1CN-detail-c_!!2222387482083-0-cib.jpg",
    ]
    assert detail_items_for_manual_selection(manifest) == manifest["manual_detail_candidates"]


def test_manual_image_assets_download_selected_roles_into_backend_folders(tmp_path: Path):
    product = CollectedProduct(id=50, name="manual assets")
    selected_assets = [
        {
            "url": "https://cbu01.alicdn.com/img/main.jpg",
            "role": "main",
            "source": "#dt-tab img",
            "order": 1,
            "use_for_ai": False,
            "use_for_translation": True,
        },
        {
            "url": "https://cbu01.alicdn.com/img/detail.jpg",
            "role": "detail",
            "source": ".de-description-detail img",
            "order": 2,
            "use_for_ai": True,
            "use_for_translation": True,
        },
    ]

    def fake_fetch(url: str) -> tuple[bytes, str]:
        return b"manual-image-bytes", "image/jpeg"

    manifest = build_manual_image_asset_manifest(
        product=product,
        base_dir=tmp_path,
        selected_assets=selected_assets,
        fetcher=fake_fetch,
    )

    assert manifest["counts"] == {"main": 1, "gallery": 0, "sku": 0, "detail": 1, "unknown": 0}
    assert manifest["downloaded"] == 2
    assert manifest["failed"] == 0
    assert (tmp_path / "50" / "manual" / "main").is_dir()
    assert (tmp_path / "50" / "manual" / "detail").is_dir()
    assert (tmp_path / "50" / "manual" / "asset_manifest.json").exists()
    detail_item = manifest["items"][1]
    assert detail_item["role"] == "detail"
    assert detail_item["source"] == ".de-description-detail img"
    assert detail_item["use_for_ai"] is True
    assert Path(detail_item["local_path"]).exists()


def test_manual_image_assets_reports_failed_download_reasons(tmp_path: Path):
    product = CollectedProduct(id=51, name="manual assets with failure")
    selected_assets = [
        {
            "url": "https://cbu01.alicdn.com/img/detail-fail.jpg",
            "role": "detail",
            "source": ".de-description-detail img",
            "order": 1,
            "use_for_ai": True,
            "use_for_translation": True,
        },
    ]

    def fake_fetch(url: str) -> tuple[bytes, str]:
        raise RuntimeError("HTTP 403 forbidden")

    manifest = build_manual_image_asset_manifest(
        product=product,
        base_dir=tmp_path,
        selected_assets=selected_assets,
        fetcher=fake_fetch,
    )

    assert manifest["downloaded"] == 0
    assert manifest["failed"] == 1
    assert manifest["failure_details"] == [
        {
            "url": "https://cbu01.alicdn.com/img/detail-fail.jpg",
            "role": "detail",
            "source": ".de-description-detail img",
            "error": "HTTP 403 forbidden",
        }
    ]


def test_manual_selection_overrides_ai_image_inputs(tmp_path: Path):
    auto_url = "https://cbu01.alicdn.com/img/auto-detail.jpg"
    manual_url = "https://cbu01.alicdn.com/img/manual-detail.jpg"
    product = CollectedProduct(
        id=52,
        name="manual selected detail",
        all_images=json.dumps(
            [
                {"url": auto_url, "source_role": "detail_image", "natural_width": 790, "natural_height": 1600},
                {"url": manual_url, "source_role": "detail_image", "natural_width": 790, "natural_height": 1500},
            ]
        ),
    )
    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=1)

    updated = apply_manual_selection_to_manifest(manifest, [manual_url])

    assert updated["manual_selection_applied"] is True
    assert updated["manual_selection_count"] == 1
    assert updated["selected_ai_images"] == [
        {
            "url": manual_url,
            "role": "detail",
            "source_field": "all_images",
            "local_path": "",
        }
    ]


def test_manual_asset_manifest_feeds_image_evidence_when_auto_manifest_lacks_download(tmp_path: Path):
    auto_url = "https://cbu01.alicdn.com/img/auto-detail.jpg"
    manual_url = "https://cbu01.alicdn.com/img/manual-downloaded-detail.jpg"
    product = CollectedProduct(
        id=56,
        name="manual downloaded detail",
        all_images=json.dumps(
            [{"url": auto_url, "source_role": "detail_image", "natural_width": 790, "natural_height": 1600}]
        ),
    )
    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=1)
    manual_asset_manifest = {
        "items": [
            {
                "url": manual_url,
                "role": "detail",
                "source": ".de-description-detail img",
                "download_status": "downloaded",
                "local_path": str(tmp_path / "56" / "manual" / "detail" / "manual.jpg"),
                "content_type": "image/jpeg",
                "use_for_ai": True,
            }
        ]
    }

    merged = merge_manual_asset_manifest(manifest, manual_asset_manifest)

    assert [item["url"] for item in merged["manual_detail_candidates"]] == [auto_url, manual_url]
    assert merged["selected_ai_images"] == [
        {
            "url": manual_url,
            "role": "detail",
            "source_field": ".de-description-detail img",
            "local_path": str(tmp_path / "56" / "manual" / "detail" / "manual.jpg"),
        }
    ]
    assert merged["manual_selection_applied"] is True
    assert merged["blocker"] == ""


def test_vision_analysis_uses_only_selected_detail_images(tmp_path: Path, monkeypatch):
    detail_url = "https://cbu01.alicdn.com/img/detail.jpg"
    product = CollectedProduct(
        id=45,
        name="detail evidence only",
        main_image="https://cbu01.alicdn.com/img/main.jpg",
        sku_images='["https://cbu01.alicdn.com/img/sku.jpg"]',
        all_images=f'[{{"url":"{detail_url}","source_role":"detail_image"}}]',
    )
    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=8)
    monkeypatch.delenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", raising=False)
    monkeypatch.delenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", raising=False)
    monkeypatch.setenv("MINIMAX_API_KEY", "global-secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        source_image = payload["messages"][1]["content"][1]["image_url"]["url"]
        calls.append(source_image)
        return {"choices": [{"message": {"content": '{"findings":[]}'}}]}

    report = run_image_evidence_vision_analysis(
        product=product,
        manifest=manifest,
        http_post=fake_post,
        run_validation=False,
    )

    assert report["status"] == "vision_analysis_completed"
    assert report["analysis_performed"] is True
    assert report["selected_image_count"] == 1
    assert calls == [detail_url]


def test_vision_analysis_falls_back_to_global_minimax_key_after_auth_error(tmp_path: Path, monkeypatch):
    detail_url = "https://cbu01.alicdn.com/img/detail.jpg"
    product = CollectedProduct(
        id=55,
        name="detail evidence with fallback key",
        all_images=f'[{{"url":"{detail_url}","source_role":"detail_image"}}]',
    )
    manifest = build_image_evidence_manifest(product, tmp_path, download=False, max_ai_images=8)
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER", "minimax")
    monkeypatch.setenv("SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY", "stale-vision-key")
    monkeypatch.setenv("MINIMAX_API_KEY", "global-secret-test-key")
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append(headers["Authorization"])
        if headers["Authorization"] == "Bearer stale-vision-key":
            raise RuntimeError(
                "vision provider HTTP 401: "
                "{\"error\":{\"type\":\"authorized_error\",\"message\":\"login fail: "
                "Please carry the API secret key in the 'Authorization' field\"}}"
            )
        return {"choices": [{"message": {"content": json.dumps({"findings": []})}}]}

    report = run_image_evidence_vision_analysis(
        product=product,
        manifest=manifest,
        http_post=fake_post,
        run_validation=False,
    )

    assert report["status"] == "vision_analysis_completed"
    assert report["api_key_env_used"] == "MINIMAX_API_KEY"
    assert report["api_key_fallback_attempted"] is True
    assert report["auth_failed_api_key_envs"] == ["SEMIAUTO_DETAIL_IMAGE_VISION_API_KEY"]
    assert calls == ["Bearer stale-vision-key", "Bearer global-secret-test-key"]
