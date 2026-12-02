"""new projects start at a 0.70 similarity threshold

Embedding re-evaluation (Keval/Heet — US-05, US-06, NFR-37; eval/reports/s6_embedding_threshold.md,
ADR-33): at 0.75 the embedding pre-filter passed only half of the labelled issue pairs of the
benchmark (50% document style, 49% post style); at 0.70 it passes 70% and 65% for about 40% more
LLM pair calls. Only the default for **new** projects changes: existing projects keep the value
they have (a manager may already have tuned it, US-06), so no row is updated.

The application sets the value from ``SIMILARITY_THRESHOLD_DEFAULT`` when it creates a project;
the column default covers rows inserted any other way.

Revision ID: 0012b
Revises: 0013
Create Date: 2027-01-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012b"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "projects",
        "similarity_threshold",
        existing_type=sa.Float(),
        existing_nullable=False,
        server_default=sa.text("0.70"),
    )


def downgrade() -> None:
    op.alter_column(
        "projects",
        "similarity_threshold",
        existing_type=sa.Float(),
        existing_nullable=False,
        server_default=sa.text("0.75"),
    )
