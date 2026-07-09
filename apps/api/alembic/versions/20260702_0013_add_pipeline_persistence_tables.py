from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0013"
down_revision = "20260702_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_pipeline_statuses (
            platform varchar(50) primary key,
            mode varchar(50) not null,
            started_at timestamptz null,
            last_scheduled_run_at timestamptz null,
            next_scheduled_run_at timestamptz null,
            interval_label varchar(100) null,
            message text null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        """
        create table if not exists social_pipeline_executions (
            job_id uuid primary key,
            platform varchar(50) not null,
            execution_type varchar(50) not null,
            job_type varchar(100) not null,
            target_account text null,
            status varchar(50) not null,
            started_at timestamptz null,
            finished_at timestamptz null,
            stage_progress_json jsonb null,
            duration varchar(50) null,
            error_message text null,
            found integer null,
            new_count integer null,
            processed integer null,
            failed integer null,
            retry_kind varchar(50) null,
            retry_payload_json jsonb null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_pipeline_executions_platform_started_at
        on social_pipeline_executions (platform, started_at desc)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_pipeline_executions_platform_started_at")
    op.execute("drop table if exists social_pipeline_executions")
    op.execute("drop table if exists social_pipeline_statuses")
