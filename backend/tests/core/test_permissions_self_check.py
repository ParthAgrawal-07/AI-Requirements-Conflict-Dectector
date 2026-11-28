"""Permission catalogue self-check and the role-assignment rule (Parth — US-27, US-26, US-49).

Each inconsistency the import-time self-check guards against fails loudly, and ``may_assign``
follows its three-step rule.
"""

import pytest

from app.core import permissions as perms
from app.core.permissions import DefaultRole

pytestmark = pytest.mark.unit


def test_a_protected_only_grant_the_role_does_not_hold_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perms, "_PROTECTED_ONLY", frozenset({(DefaultRole.VIEWER, "rcr.merge")}))
    with pytest.raises(RuntimeError, match="protected-only for rcr.merge but does not hold it"):
        perms._self_check()


def test_join_code_forbidden_roles_must_be_default_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        perms, "JOIN_CODE_FORBIDDEN_ROLES", frozenset({DefaultRole.OWNER, "Not a role"})
    )
    with pytest.raises(RuntimeError, match="must name default roles"):
        perms._self_check()


def test_join_code_forbidden_permissions_must_be_in_the_catalogue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        perms, "JOIN_CODE_FORBIDDEN_PERMISSIONS", frozenset({"workspace.manage", "made.up"})
    )
    with pytest.raises(RuntimeError, match="must be catalogue permissions"):
        perms._self_check()


def test_the_shipped_tables_pass_the_self_check() -> None:
    perms._self_check()


@pytest.mark.parametrize(
    ("held", "role", "allowed"),
    [
        ({"workspace.manage", "view"}, {"workspace.manage"}, True),
        ({"roles.manage", "view"}, {"workspace.manage"}, False),
        ({"roles.manage"}, {"view", "rcr.merge"}, True),
        ({"view", "rcr.merge"}, {"view"}, True),
        ({"view"}, {"view", "rcr.merge"}, False),
    ],
)
def test_may_assign(held: set[str], role: set[str], allowed: bool) -> None:
    assert perms.may_assign(frozenset(held), frozenset(role)) is allowed


def test_catalogue_helpers() -> None:
    assert perms.is_valid_permission("view") and not perms.is_valid_permission("nope")
    assert perms.unknown_permissions(["view", "b.x", "a.x", "b.x"]) == ["a.x", "b.x"]
    assert DefaultRole.COMPLIANCE_REVIEWER in perms.holders_of("protected.signoff")
