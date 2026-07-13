from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260713_0032"
down_revision = "20260709_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_extraction_jobs
            add column if not exists pipeline_job_id uuid null
        """
    )
    op.execute(
        """
        create index if not exists idx_social_extraction_jobs_pipeline_job_id
        on social_extraction_jobs (platform, pipeline_job_id, created_at desc)
        where pipeline_job_id is not null
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_extraction_jobs_pipeline_job_id")
    op.execute(
        """
        alter table if exists social_extraction_jobs
            drop column if exists pipeline_job_id
        """
    )
