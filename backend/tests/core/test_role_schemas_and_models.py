"""Role schemas and the User/Role models' small helpers (Parth — US-49, FR-78; Role 5 — FR-37).

Unit tests: name/permission normalisation on create and update, and ``repr`` that never leaks a
password hash.
"""

import uuid

import pytest
from pydantic import ValidationError

from app.models import PlatformRole, Role, User
from app.models.role import RolePermission
from app.schemas.roles import RoleCreate, RoleUpdate

pytestmark = pytest.mark.unit


def test_create_strips_the_name_and_dedupes_and_sorts_permissions() -> None:
    body = RoleCreate(name="  Auditor ", permissions=["view", "audit.export", "view"])
    assert body.name == "Auditor"
    assert body.permissions == ["audit.export", "view"]


def test_a_blank_name_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Name must not be blank"):
        RoleCreate(name="   ", permissions=["view"])


def test_update_leaves_unset_fields_none() -> None:
    body = RoleUpdate(description="only the description")
    assert body.name is None and body.permissions is None
    explicit = RoleUpdate(name=None, permissions=None)
    assert explicit.name is None and explicit.permissions is None
    renamed = RoleUpdate(name=" New ", permissions=["view", "view"])
    assert (renamed.name, renamed.permissions) == ("New", ["view"])


def test_user_repr_and_platform_admin_flag() -> None:
    user = User(id=uuid.uuid4(), email="a@example.com", hashed_password="secret-hash")
    assert "secret-hash" not in repr(user)
    assert repr(user) == f"User(id={user.id}, email='a@example.com')"
    assert user.is_platform_admin is False
    user.platform_role = PlatformRole.PLATFORM_ADMIN
    assert user.is_platform_admin is True


def test_role_repr_and_permission_names() -> None:
    role = Role(id=uuid.uuid4(), name="Auditor", is_default=False)
    role.permissions = [
        RolePermission(permission="view"),
        RolePermission(permission="audit.export"),
    ]
    assert repr(role) == f"Role(id={role.id}, name='Auditor', default=False)"
    assert role.permission_names == frozenset({"view", "audit.export"})
