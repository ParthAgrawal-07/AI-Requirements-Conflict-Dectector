"""Durable analysis work, document claims and candidate retirement (US-03, US-31, FR-98).

Revision ID: 0013
Revises: 0012a
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("processing_token", sa.Uuid(), nullable=True))
    op.add_column(
        "documents", sa.Column("processing_lease_until", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "candidate_pairs",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "analysis_work_items",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(5), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.String(6), nullable=True),
        sa.Column("next_dispatch_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("run_id", "kind", "subject_id"),
        sa.ForeignKeyConstraint(["run_id"], ["analysis_runs.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "kind IN ('pair', 'check')", name=op.f("ck_analysis_work_items_kind_values")
        ),
        sa.CheckConstraint(
            "outcome IN ('done', 'failed')", name=op.f("ck_analysis_work_items_outcome_values")
        ),
    )
    op.create_index(
        "ix_analysis_work_items_pending",
        "analysis_work_items",
        ["next_dispatch_at"],
        postgresql_where=sa.text("outcome IS NULL"),
    )
    # Fix live AI findings that were stored against a prior pair version.
    op.execute(
        """
        UPDATE findings AS f SET is_stale = true
        FROM candidate_pairs AS pair, requirements AS a, requirements AS b
        WHERE f.candidate_pair_id = pair.id AND f.source = 'ai' AND NOT f.is_stale
          AND a.id = pair.requirement_a_id AND b.id = pair.requirement_b_id
          AND pair.a_version IS NOT NULL AND pair.b_version IS NOT NULL
          AND (pair.a_version <> a.current_version OR pair.b_version <> b.current_version)
        """
    )
    # Old pairs below threshold can already be blocking approvals. Keep their historical references.
    op.execute(
        """
        UPDATE candidate_pairs AS pair SET is_active = false
        FROM requirements AS a, requirements AS b, projects AS p, embeddings AS ea, embeddings AS eb
        WHERE a.id = pair.requirement_a_id AND b.id = pair.requirement_b_id
          AND p.id = a.project_id
          AND ea.requirement_id = a.id AND eb.requirement_id = b.id
          AND (pair.a_version IS DISTINCT FROM a.current_version
               OR pair.b_version IS DISTINCT FROM b.current_version)
          AND ea.vector <=> eb.vector > 1 - p.similarity_threshold
        """
    )

    # Prior lifecycle approvals and imports did not advance the baseline marker.
    op.execute(
        """
        UPDATE consequence_reports AS report SET is_stale = true
        FROM change_requests AS proposal
        WHERE proposal.id = report.change_request_id AND NOT report.is_stale
          AND (
            EXISTS (
              SELECT 1 FROM requirement_transitions AS event
              JOIN requirements AS requirement ON requirement.id = event.requirement_id
              WHERE requirement.project_id = proposal.project_id
                AND event.to_state IN ('Approved', 'Implemented')
                AND event.created_at > report.created_at
            )
            OR EXISTS (
              SELECT 1 FROM requirements AS requirement
              JOIN documents AS document ON document.id = requirement.document_id
              WHERE requirement.project_id = proposal.project_id
                AND document.import_mode = 'baseline'
                AND requirement.created_at > report.created_at
            )
          )
        """
    )


def downgrade() -> None:
    op.drop_table("analysis_work_items")
    op.drop_column("candidate_pairs", "is_active")
    op.drop_column("documents", "processing_lease_until")
    op.drop_column("documents", "processing_token")
