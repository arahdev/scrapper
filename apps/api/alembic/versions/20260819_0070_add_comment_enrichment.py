from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260819_0070"
down_revision = "20260819_0069"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_comment_enrichments (
            id bigserial primary key,
            comment_id bigint not null,
            sentiment varchar(20) null,
            sentiment_score numeric(5, 4) null,
            sentiment_model varchar(160) null,
            sentiment_status varchar(20) not null default 'PENDING',
            sentiment_error_message text null,
            emotion varchar(40) null,
            emotion_score numeric(5, 4) null,
            emotion_model varchar(160) null,
            emotion_status varchar(20) not null default 'PENDING',
            emotion_error_message text null,
            embedding double precision[] null,
            embedding_model varchar(160) null,
            embedding_status varchar(20) not null default 'PENDING',
            embedding_error_message text null,
            enrichment_version varchar(40) not null default 'comment-enrichment-v1',
            processed_at timestamptz null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_comment_enrichments_comment_id_fkey
                foreign key (comment_id) references social_comments(id) on delete cascade,
            constraint social_comment_enrichments_comment_id_key unique (comment_id),
            constraint social_comment_enrichments_step_status_check
                check (
                    sentiment_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED')
                    and emotion_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED')
                    and embedding_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED')
                ),
            constraint social_comment_enrichments_sentiment_check
                check (sentiment is null or sentiment in ('POSITIVE', 'NEUTRAL', 'NEGATIVE')),
            constraint social_comment_enrichments_score_check
                check (
                    (sentiment_score is null or sentiment_score between 0 and 1)
                    and (emotion_score is null or emotion_score between 0 and 1)
                )
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_comment_enrichments_sentiment_status
        on social_comment_enrichments (sentiment_status, comment_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_comment_enrichments_emotion_status
        on social_comment_enrichments (emotion_status, comment_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_comment_enrichments_embedding_status
        on social_comment_enrichments (embedding_status, comment_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_comment_enrichments_processed_at
        on social_comment_enrichments (processed_at desc)
        """
    )
    op.execute(
        """
        create table if not exists comment_enrichment_jobs (
            job_id uuid primary key,
            celery_task_id varchar(80) null,
            platform varchar(40) not null,
            run_mode varchar(10) not null,
            status varchar(20) not null default 'QUEUED',
            current_step varchar(20) null,
            requested_steps text[] not null default array[]::text[],
            max_items integer not null,
            force_reprocess boolean not null default false,
            retry_failed boolean not null default false,
            selected_count integer not null default 0,
            processed_count integer not null default 0,
            failed_count integer not null default 0,
            progress_percentage numeric(5, 2) not null default 0,
            payload_json jsonb not null default '{}'::jsonb,
            result_json jsonb null,
            error_message text null,
            started_at timestamptz null,
            finished_at timestamptz null,
            duration varchar(50) null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint comment_enrichment_jobs_run_mode_check
                check (run_mode in ('AUTO', 'MANUAL')),
            constraint comment_enrichment_jobs_status_check
                check (status in ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')),
            constraint comment_enrichment_jobs_current_step_check
                check (
                    current_step is null
                    or current_step in ('sentiment', 'emotion', 'embedding', 'completed')
                ),
            constraint comment_enrichment_jobs_requested_steps_check
                check (
                    requested_steps <@ array['sentiment', 'emotion', 'embedding']::text[]
                ),
            constraint comment_enrichment_jobs_counts_check
                check (
                    max_items > 0
                    and selected_count >= 0
                    and processed_count >= 0
                    and failed_count >= 0
                    and progress_percentage between 0 and 100
                )
        )
        """
    )
    op.execute(
        """
        create unique index if not exists idx_comment_enrichment_jobs_one_active
        on comment_enrichment_jobs ((true))
        where status in ('QUEUED', 'RUNNING')
        """
    )
    op.execute(
        """
        create index if not exists idx_comment_enrichment_jobs_platform_started
        on comment_enrichment_jobs (platform, (coalesce(started_at, created_at)) desc)
        """
    )
    op.execute(
        """
        create unique index if not exists idx_pipeline_runs_cycle_comment_enrichment_once
        on pipeline_runs (cycle_id)
        where cycle_id is not null
          and job_type = 'comment_enrichment'
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_pipeline_runs_cycle_comment_enrichment_once")
    op.execute("drop index if exists idx_comment_enrichment_jobs_platform_started")
    op.execute("drop index if exists idx_comment_enrichment_jobs_one_active")
    op.execute("drop table if exists comment_enrichment_jobs")
    op.execute("drop index if exists idx_social_comment_enrichments_processed_at")
    op.execute("drop index if exists idx_social_comment_enrichments_embedding_status")
    op.execute("drop index if exists idx_social_comment_enrichments_emotion_status")
    op.execute("drop index if exists idx_social_comment_enrichments_sentiment_status")
    op.execute("drop table if exists social_comment_enrichments")
