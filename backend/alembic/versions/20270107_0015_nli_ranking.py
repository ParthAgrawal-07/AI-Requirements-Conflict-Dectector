"""NLI cross-encoder scores on candidate pairs and a dispatch priority on work items (ADR-38).

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("candidate_pairs", sa.Column("nli_contradiction", sa.Float(), nullable=True))
    op.add_column("candidate_pairs", sa.Column("nli_entailment", sa.Float(), nullable=True))
    op.add_column("candidate_pairs", sa.Column("nli_model", sa.String(128), nullable=True))
    op.add_column("analysis_work_items", sa.Column("priority", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("analysis_work_items", "priority")
    op.drop_column("candidate_pairs", "nli_model")
    op.drop_column("candidate_pairs", "nli_entailment")
    op.drop_column("candidate_pairs", "nli_contradiction")
