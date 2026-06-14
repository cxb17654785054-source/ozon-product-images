from fastapi.testclient import TestClient

from app.main import app


def test_collection_image_assets_static_manifest_is_served():
    response = TestClient(app).get("/image-assets/38/manifest.json")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
