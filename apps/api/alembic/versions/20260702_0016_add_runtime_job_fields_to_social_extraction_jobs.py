from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0016"
down_revision = "20260702_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_extraction_jobs
            add column if not exists job_id uuid
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            add column if not exists target_url text
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            add column if not exists extraction_mode varchar(50)
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            add column if not exists result_json jsonb
        """
    )
    op.execute(
        """
        create unique index if not exists idx_social_extraction_jobs_job_id
        on social_extraction_jobs (job_id)
        where job_id is not null
        """
    )
    op.execute(
        """
        create index if not exists idx_social_extraction_jobs_platform_created_at
        on social_extraction_jobs (platform, created_at desc)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_extraction_jobs_platform_created_at")
    op.execute("drop index if exists idx_social_extraction_jobs_job_id")
    op.execute(
        "alter table if exists social_extraction_jobs drop column if exists result_json"
    )
    op.execute(
        "alter table if exists social_extraction_jobs drop column if exists extraction_mode"
    )
    op.execute(
        "alter table if exists social_extraction_jobs drop column if exists target_url"
    )
    op.execute(
        "alter table if exists social_extraction_jobs drop column if exists job_id"
    )
