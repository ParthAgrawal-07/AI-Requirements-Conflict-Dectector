"""new projects start at a 0.60 similarity threshold

One-vs-many classification (NFR-28, US-05; ADR-33 addendum): pairs that share a requirement are
now classified in one LLM call, so a lower threshold costs extra *pairs* but few extra *calls*.
At 0.60 the embedding pre-filter passes 85% of the benchmark's labelled document issue pairs and
76% of the post-style ones (70% / 65% at 0.70; eval/reports/s6_embedding_threshold.md).

As in 0012b only the default for **new** projects changes: existing projects keep the value they
have (a manager may have tuned it, US-06), so no row is updated.

Revision ID: 0012c
Revises: 0012b
Create Date: 2027-01-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012c"
down_revision: str | None = "0012b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "projects",
        "similarity_threshold",
        existing_type=sa.Float(),
        existing_nullable=False,
        server_default=sa.text("0.60"),
    )


def downgrade() -> None:
    op.alter_column(
        "projects",
        "similarity_threshold",
        existing_type=sa.Float(),
        existing_nullable=False,
        server_default=sa.text("0.70"),
    )
