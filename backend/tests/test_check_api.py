import io
import uuid

from carat_algorithms.core import get_checks
from fastapi.testclient import TestClient
from PIL import Image


def test_check_returns_one_result_per_registered_check(client: TestClient) -> None:
    product_id = client.post("/api/products", json={"attributes": {"gtin": "3614272049529"}}).json()["id"]

    response = client.post(f"/api/products/{product_id}/check")

    assert response.status_code == 200
    results = response.json()
    assert [result["check_id"] for result in results] == [check.check_id for check in get_checks()]
    assert set(results[0]) == {"check_id", "status", "reason_code", "explanation", "field_refs", "algorithm_version"}


def test_check_of_unknown_product_returns_404(client: TestClient) -> None:
    assert client.post(f"/api/products/{uuid.uuid4()}/check").status_code == 404


def test_product_without_runs_has_empty_history(client: TestClient) -> None:
    product_id = client.post("/api/products").json()["id"]

    response = client.get(f"/api/products/{product_id}/check/history")

    assert response.status_code == 200
    assert response.json() == []
    assert client.get(f"/api/products/{uuid.uuid4()}/check/history").status_code == 404


def test_check_history_keeps_results_and_card_snapshots(client: TestClient) -> None:
    created = client.post(
        "/api/products",
        json={"attributes": {"fullName": "Парфюмерная вода Example, 50 мл", "volume": {"value": 50, "unit": "мл"}}},
    ).json()
    product_path = f"/api/products/{created['id']}"
    check_path = f"{product_path}/check"
    image = io.BytesIO()
    Image.new("RGB", (1, 1)).save(image, format="PNG")
    photo = client.post(
        f"{product_path}/photos",
        files={"file": ("photo.png", image.getvalue(), "image/png")},
        data={"perspective": "front", "packageId": "main"},
    )
    assert photo.status_code == 201
    photo_id = photo.json()["id"]
    before = client.get(product_path).json()
    first = client.post(check_path)

    assert client.patch(product_path, json={"attributes": {"fullName": "Духи Example", "volume": None}}).is_success
    assert client.delete(f"{product_path}/photos/{photo_id}").status_code == 204
    after = client.get(product_path).json()
    second = client.post(check_path)

    response = client.get(f"{check_path}/history")

    assert (first.status_code, second.status_code, response.status_code) == (200, 200, 200)
    newer, older = response.json()
    assert newer["id"] != older["id"]
    assert newer["checkedAt"] >= older["checkedAt"]
    assert newer["results"] == second.json()
    assert older["results"] == first.json()
    assert newer["results"] != older["results"]
    assert newer["product"] == after
    assert older["product"] == {
        **before,
        "photos": [
            {
                "id": photo_id,
                "perspective": "front",
                "packageId": "main",
                "contentType": "image/png",
                "sizeBytes": len(image.getvalue()),
            }
        ],
    }
    assert older["resultsByField"]["tnVedCode"] == []
    for field in ("fullName", "volume", "photos"):
        assert older["resultsByField"][field] == [result for result in first.json() if field in result["field_refs"]]
        assert older["resultsByField"][field]
    assert newer["resultsByField"]["volume"]

    other_id = client.post("/api/products").json()["id"]
    assert client.get(f"/api/products/{other_id}/check/history").json() == []
