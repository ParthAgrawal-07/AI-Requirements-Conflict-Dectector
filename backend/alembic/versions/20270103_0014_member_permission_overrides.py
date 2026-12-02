"""Per-member permission grants and revokes on top of the role (US-26, US-49);
archiving an uploaded SRS document (US-01).

Revision ID: 0014
Revises: 0013b
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "member_permission_overrides",
        sa.Column("membership_id", sa.Uuid(), nullable=False),
        sa.Column("permission", sa.String(64), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("set_by", sa.Uuid(), nullable=False),
        sa.Column(
            "set_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("membership_id", "permission"),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["set_by"], ["users.id"], ondelete="RESTRICT"),
    )

    op.add_column("documents", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("archived_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_documents_archived_by_users"),
        "documents",
        "users",
        ["archived_by"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_documents_archived_by_users"), "documents", type_="foreignkey")
    op.drop_column("documents", "archived_by")
    op.drop_column("documents", "archived_at")
    op.drop_table("member_permission_overrides")
