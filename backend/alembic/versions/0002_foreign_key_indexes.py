"""Indexes for foreign keys that had none. Deleting a resume, job or candidate no longer reads whole tables.

Adds indexes only; no data is changed.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

COLUMNS = (
    ("candidate_comparisons", "job_id"),
    ("comparison_members", "candidate_id"),
    ("interview_questions", "job_id"),
    ("resume_analyses", "job_id"),
    ("resumes", "similar_to_id"),
    ("resumes", "target_job_id"),
    ("screening_results", "resume_id"),
    ("screening_results", "run_id"),
)


def upgrade() -> None:
    for table, column in COLUMNS:
        op.create_index(op.f(f"ix_{table}_{column}"), table, [column])


def downgrade() -> None:
    for table, column in reversed(COLUMNS):
        op.drop_index(op.f(f"ix_{table}_{column}"), table_name=table)
