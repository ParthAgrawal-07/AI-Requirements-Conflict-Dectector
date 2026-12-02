"""Admin CLI guards and entry point (Role 5; Parth — FR-37, SX-02).

The demo seeder's two "cannot happen" guards fail loudly instead of committing a half-built demo,
the password prompt is used when ``--password`` is omitted, and ``python -m app.cli`` exits with
``main``'s code.
"""

import runpy
import sys
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cli
from app.models import PlatformRole, User


@pytest.fixture(autouse=True)
def _use_test_session(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    @contextmanager
    def scope() -> Iterator[Session]:
        yield db_session
        db_session.commit()

    monkeypatch.setattr(cli, "session_scope", scope)


def test_seeding_with_no_roles_refuses_rather_than_build_a_demo_without_a_workspace(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "DefaultRole", [])
    with pytest.raises(RuntimeError, match="demo workspace was not created"):
        cli._seed_demo(db_session)


def test_seeding_refuses_when_the_demo_owner_cannot_be_found(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = cli.get_user_by_email
    owner_email = cli._demo_email(cli.DefaultRole.OWNER)
    lookups = {"owner": 0}

    def lookup(db: Session, email: str) -> User | None:
        if email == owner_email:
            lookups["owner"] += 1
            if lookups["owner"] > 1:  # the post-loop lookup: as if the owner vanished
                return None
        return real(db, email)

    monkeypatch.setattr(cli, "get_user_by_email", lookup)
    with pytest.raises(RuntimeError, match="demo owner was not created"):
        cli._seed_demo(db_session)


def test_create_admin_prompts_for_the_password_when_it_is_not_given(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prompts: list[str] = []

    def prompt(text: str) -> str:
        prompts.append(text)
        return "a-very-long-password"

    monkeypatch.setattr(cli.getpass, "getpass", prompt)
    code = cli.main(["create-admin", "--email", "quiet@example.com", "--name", "Quiet"])

    assert code == 0 and prompts == ["Password: "]
    user = db_session.scalars(select(User).where(User.email == "quiet@example.com")).one()
    assert user.platform_role is PlatformRole.PLATFORM_ADMIN
    assert "Created platform administrator" in capsys.readouterr().out


def test_running_the_module_exits_with_mains_code(monkeypatch: pytest.MonkeyPatch) -> None:
    # No sub-command: argparse refuses before anything touches the database.
    monkeypatch.setattr(sys, "argv", ["python -m app.cli"])
    monkeypatch.delitem(sys.modules, "app.cli", raising=False)
    with pytest.raises(SystemExit) as exited:
        runpy.run_module("app.cli", run_name="__main__")
    assert exited.value.code == 2
