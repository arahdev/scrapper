from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260723_0048"
down_revision = "20260723_0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_issue_detection_jobs (
            job_id uuid primary key,
            celery_task_id varchar(80) null,
            platform varchar(40) not null,
            step varchar(60) not null,
            status varchar(20) not null default 'RUNNING',
            payload_json jsonb not null default '{}'::jsonb,
            result_json jsonb null,
            error_message text null,
            retry_count integer not null default 0,
            input_token_count integer null,
            output_token_count integer null,
            started_at timestamptz not null default now(),
            finished_at timestamptz null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_issue_detection_jobs_status_check
                check (status in ('RUNNING', 'SUCCEEDED', 'FAILED', 'RETRYING')),
            constraint social_issue_detection_jobs_retry_count_check
                check (retry_count >= 0),
            constraint social_issue_detection_jobs_input_token_count_check
                check (input_token_count is null or input_token_count >= 0),
            constraint social_issue_detection_jobs_output_token_count_check
                check (output_token_count is null or output_token_count >= 0)
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_detection_jobs_platform_started
        on social_issue_detection_jobs (platform, started_at desc)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_detection_jobs_status_updated
        on social_issue_detection_jobs (status, updated_at desc)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_detection_jobs_celery_task
        on social_issue_detection_jobs (celery_task_id)
        where celery_task_id is not null
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_issue_detection_jobs_celery_task")
    op.execute("drop index if exists idx_social_issue_detection_jobs_status_updated")
    op.execute("drop index if exists idx_social_issue_detection_jobs_platform_started")
    op.execute("drop table if exists social_issue_detection_jobs")
