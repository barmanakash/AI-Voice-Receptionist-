"""Roles and permissions.

Purpose: one place that defines what each role may do.
The platform Super Admin intentionally has NO tenant data permissions;
it only gets platform-level permissions (admin panel, Phase 17).
"""

SUPER_ADMIN = "super_admin"
BUSINESS_OWNER = "business_owner"
BUSINESS_ADMIN = "business_admin"
RECEPTIONIST_MANAGER = "receptionist_manager"
STAFF = "staff"

TENANT_ROLES = {BUSINESS_OWNER, BUSINESS_ADMIN, RECEPTIONIST_MANAGER, STAFF}

ALL_TENANT_PERMISSIONS = {
    "org:read",
    "org:update",
    "members:read",
    "members:manage",
    "receptionist:read",
    "receptionist:manage",
    "knowledge:manage",
    "calls:read",
    "appointments:manage",
    "leads:manage",
    "analytics:read",
    "billing:manage",
}

ROLE_PERMISSIONS: dict[str, set[str]] = {
    SUPER_ADMIN: {"platform:manage"},
    BUSINESS_OWNER: set(ALL_TENANT_PERMISSIONS),
    BUSINESS_ADMIN: ALL_TENANT_PERMISSIONS - {"billing:manage"},
    RECEPTIONIST_MANAGER: {
        "org:read",
        "receptionist:read",
        "receptionist:manage",
        "knowledge:manage",
        "calls:read",
        "appointments:manage",
        "leads:manage",
        "analytics:read",
    },
    STAFF: {"org:read", "calls:read", "appointments:manage", "leads:manage"},
}

# Which roles a given role may assign to new team members.
ASSIGNABLE_ROLES: dict[str, set[str]] = {
    BUSINESS_OWNER: {BUSINESS_ADMIN, RECEPTIONIST_MANAGER, STAFF},
    BUSINESS_ADMIN: {RECEPTIONIST_MANAGER, STAFF},
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


def can_assign_role(actor_role: str, target_role: str) -> bool:
    return target_role in ASSIGNABLE_ROLES.get(actor_role, set())
