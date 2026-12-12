"""Tenant isolation and role permission tests."""
import pytest
from bson import ObjectId

from app.core.tenant import TenantCollection
from tests.helpers import auth_header, login_user, register_user


async def test_members_are_scoped_to_own_organization(client):
    a = await register_user(client, "owner-a@a.com", business="Org A")
    b = await register_user(client, "owner-b@b.com", business="Org B")

    members_a = (await client.get("/organizations/members", headers=auth_header(a))).json()
    members_b = (await client.get("/organizations/members", headers=auth_header(b))).json()

    assert [m["email"] for m in members_a] == ["owner-a@a.com"]
    assert [m["email"] for m in members_b] == ["owner-b@b.com"]


async def test_current_organization_is_own(client):
    a = await register_user(client, "owner-a@a.com", business="Org A")
    b = await register_user(client, "owner-b@b.com", business="Org B")
    assert (await client.get("/organizations/current", headers=auth_header(a))).json()["name"] == "Org A"
    assert (await client.get("/organizations/current", headers=auth_header(b))).json()["name"] == "Org B"


async def test_token_for_org_without_membership_is_rejected(client, db):
    """A validly signed token for an org the user does not belong to must fail."""
    from app.core.config import get_settings
    from app.core.security import create_access_token

    a = await register_user(client, "owner-a@a.com", business="Org A")
    b = await register_user(client, "owner-b@b.com", business="Org B")
    user_a = await db.users.find_one({"email": "owner-a@a.com"})
    org_b = await db.organizations.find_one({"name": "Org B"})

    forged = create_access_token(str(user_a["_id"]), str(org_b["_id"]), get_settings())
    resp = await client.get(
        "/organizations/members", headers={"Authorization": f"Bearer {forged}"}
    )
    assert resp.status_code == 401


async def test_tenant_collection_forces_organization_scope(db):
    org_a, org_b = ObjectId(), ObjectId()
    col_a = TenantCollection(db.things, org_a)
    col_b = TenantCollection(db.things, org_b)

    await col_a.insert_one({"name": "secret-a"})
    await col_b.insert_one({"name": "secret-b"})

    assert [d["name"] for d in await col_a.find_many()] == ["secret-a"]
    assert [d["name"] for d in await col_b.find_many()] == ["secret-b"]

    # A caller-supplied organization_id in the filter cannot escape the scope.
    leaked = await col_b.find_many({"organization_id": org_a})
    assert [d["name"] for d in leaked] == ["secret-b"]

    # B cannot delete or modify A's documents.
    assert await col_b.delete_one({"name": "secret-a"}) == 0
    assert await col_b.update_one({"name": "secret-a"}, {"$set": {"name": "hacked"}}) == 0
    assert (await col_a.find_one({"name": "secret-a"})) is not None


async def test_tenant_collection_blocks_moving_documents(db):
    col = TenantCollection(db.things, ObjectId())
    await col.insert_one({"name": "x"})
    with pytest.raises(ValueError):
        await col.update_one({"name": "x"}, {"$set": {"organization_id": ObjectId()}})


async def test_owner_can_add_staff_and_staff_is_limited(client):
    owner = await register_user(client, "owner@acme.com")
    add = await client.post(
        "/organizations/members",
        headers=auth_header(owner),
        json={
            "email": "staff@acme.com",
            "full_name": "Staff One",
            "password": "StaffPass123",
            "role": "staff",
        },
    )
    assert add.status_code == 201

    staff = await login_user(client, "staff@acme.com", password="StaffPass123")
    me = (await client.get("/auth/me", headers=auth_header(staff))).json()
    assert me["role"] == "staff"
    assert me["organization"]["name"] == "Acme Clinic"

    # Staff has no members:read / members:manage.
    assert (await client.get("/organizations/members", headers=auth_header(staff))).status_code == 403
    denied = await client.post(
        "/organizations/members",
        headers=auth_header(staff),
        json={
            "email": "x@acme.com",
            "full_name": "X",
            "password": "Password123",
            "role": "staff",
        },
    )
    assert denied.status_code == 403


async def test_role_assignment_limits(client):
    owner = await register_user(client, "owner@acme.com")
    await client.post(
        "/organizations/members",
        headers=auth_header(owner),
        json={
            "email": "admin@acme.com",
            "full_name": "Admin",
            "password": "AdminPass123",
            "role": "business_admin",
        },
    )
    admin = await login_user(client, "admin@acme.com", password="AdminPass123")

    # Nobody can mint owners or super admins through this endpoint.
    for role in ("business_owner", "super_admin", "business_admin"):
        resp = await client.post(
            "/organizations/members",
            headers=auth_header(admin),
            json={
                "email": f"{role}@acme.com",
                "full_name": "X",
                "password": "Password123",
                "role": role,
            },
        )
        assert resp.status_code == 403, role

    ok = await client.post(
        "/organizations/members",
        headers=auth_header(admin),
        json={
            "email": "rm@acme.com",
            "full_name": "RM",
            "password": "Password123",
            "role": "receptionist_manager",
        },
    )
    assert ok.status_code == 201


async def test_added_member_cannot_see_other_organization(client):
    owner_a = await register_user(client, "owner-a@a.com", business="Org A")
    await register_user(client, "owner-b@b.com", business="Org B")
    await client.post(
        "/organizations/members",
        headers=auth_header(owner_a),
        json={
            "email": "rm@a.com",
            "full_name": "RM",
            "password": "Password123",
            "role": "receptionist_manager",
        },
    )
    rm = await login_user(client, "rm@a.com")
    org = (await client.get("/organizations/current", headers=auth_header(rm))).json()
    assert org["name"] == "Org A"
