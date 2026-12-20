"""Tests for customer CRUD, locations, and fuzzy name matching."""

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_org


def test_customer_crud_and_fuzzy_matching(client: TestClient):
    org = register_org(client, email="match@test.com")
    headers = auth_headers(org["access_token"])

    c1 = client.post(
        "/api/v1/customers",
        headers=headers,
        json={
            "name": "Sharma General Store",
            "customer_type": "retail_shop",
            "contact_person": "Ramesh Sharma",
            "city": "Noida",
            "address": "Shop 14, Sector 18",
        },
    )
    assert c1.status_code == 201
    assert len(c1.json()["locations"]) == 1

    # Exact match
    exact = client.get("/api/v1/customers/match?q=sharma%20general%20store", headers=headers)
    assert exact.status_code == 200
    assert exact.json()["exact_match"] is True
    assert exact.json()["candidates"][0]["name"] == "Sharma General Store"
    assert exact.json()["suggest_create_new"] is False

    # Partial / spoken variant
    partial = client.get("/api/v1/customers/match?q=Sharma%20Ji%20Store", headers=headers)
    assert partial.status_code == 200
    assert len(partial.json()["candidates"]) >= 1
    assert partial.json()["candidates"][0]["name"] == "Sharma General Store"

    # Completely unknown shop suggests creating new customer
    unknown = client.get("/api/v1/customers/match?q=Bansal%20Hardware%20Depot", headers=headers)
    assert unknown.status_code == 200
    assert unknown.json()["exact_match"] is False
    assert unknown.json()["suggest_create_new"] is True
