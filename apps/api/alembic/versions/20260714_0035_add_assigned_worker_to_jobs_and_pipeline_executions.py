from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260714_0035"
down_revision = "20260714_0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_extraction_jobs
            add column if not exists assigned_worker text null
        """
    )
    op.execute(
        """
        alter table if exists social_pipeline_executions
            add column if not exists assigned_worker text null
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_pipeline_executions
            drop column if exists assigned_worker
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            drop column if exists assigned_worker
        """
    )
