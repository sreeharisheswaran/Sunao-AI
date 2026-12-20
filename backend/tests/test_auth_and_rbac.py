"""Tests for authentication, JWT refresh, RBAC permissions, and tenant isolation."""

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, create_org_user, register_org


def test_register_login_refresh_and_me(client: TestClient):
    reg = register_org(client, email="owner@org1.com")
    assert reg["user"]["role"] == "admin"
    assert reg["ai_configured"] is False

    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Dup Org",
            "full_name": "Dup",
            "email": "owner@org1.com",
            "password": "StrongPassword@1",
        },
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad = client.post(
        "/api/v1/auth/login", json={"email": "owner@org1.com", "password": "wrong"}
    )
    assert bad.status_code == 401

    # Valid refresh token yields new access token
    ref = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": reg["refresh_token"]}
    )
    assert ref.status_code == 200
    assert ref.json()["access_token"]

    # Reject using access token as refresh token
    bad_ref = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": reg["access_token"]}
    )
    assert bad_ref.status_code == 401

    me = client.get("/api/v1/auth/me", headers=auth_headers(reg["access_token"]))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "owner@org1.com"


def test_rbac_manager_vs_executive_and_org_isolation(client: TestClient):
    org1 = register_org(client, org_name="Org One", email="admin@org1.com")
    org2 = register_org(client, org_name="Org Two", email="admin@org2.com")

    mgr = create_org_user(
        client, org1["access_token"], full_name="Manager One", email="mgr@org1.com", role="manager"
    )
    exec_user = create_org_user(
        client,
        org1["access_token"],
        full_name="Exec One",
        email="exec@org1.com",
        role="field_executive",
    )

    # Field executive cannot access manager analytics, audit logs, or create users
    assert (
        client.get("/api/v1/dashboard/manager", headers=auth_headers(exec_user["access_token"])).status_code
        == 403
    )
    assert (
        client.get("/api/v1/audit-logs", headers=auth_headers(exec_user["access_token"])).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/org/users",
            headers=auth_headers(exec_user["access_token"]),
            json={"full_name": "X", "email": "x@org1.com", "password": "Password@123"},
        ).status_code
        == 403
    )

    # Manager can access manager dashboard & audit logs, but cannot modify org retention or create users
    assert (
        client.get("/api/v1/dashboard/manager", headers=auth_headers(mgr["access_token"])).status_code
        == 200
    )
    assert (
        client.get("/api/v1/audit-logs", headers=auth_headers(mgr["access_token"])).status_code
        == 200
    )
    assert (
        client.patch(
            "/api/v1/org",
            headers=auth_headers(mgr["access_token"]),
            json={"audio_retention_days": 30},
        ).status_code
        == 403
    )

    # Org 2 cannot access Org 1 customer or visit
    cust = client.post(
        "/api/v1/customers",
        headers=auth_headers(org1["access_token"]),
        json={"name": "Sharma General Store", "customer_type": "retail_shop", "city": "Noida"},
    )
    assert cust.status_code == 201
    cid = cust.json()["id"]

    assert (
        client.get(f"/api/v1/customers/{cid}", headers=auth_headers(org2["access_token"])).status_code
        == 404
    )
    assert client.get("/api/v1/customers", headers=auth_headers(org2["access_token"])).json() == []
