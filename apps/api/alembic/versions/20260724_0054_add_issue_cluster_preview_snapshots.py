from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260724_0054"
down_revision = "20260724_0053"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_issue_cluster_runs (
            id uuid primary key,
            platform varchar(40) not null,
            embedding_model varchar(120) not null,
            embedding_version varchar(80) not null,
            assignment_version varchar(80) not null,
            backfill_mode boolean not null default false,
            range_start timestamptz null,
            range_end timestamptz null,
            status varchar(20) not null default 'READY',
            cluster_count integer not null default 0,
            content_count integer not null default 0,
            source_job_id uuid null,
            payload_json jsonb not null default '{}'::jsonb,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_issue_cluster_runs_status_check
                check (status in ('READY', 'GENERATING', 'GENERATED', 'FAILED'))
        )
        """
    )
    op.execute(
        """
        create table if not exists social_issue_cluster_snapshots (
            id bigserial primary key,
            cluster_run_id uuid not null references social_issue_cluster_runs(id) on delete cascade,
            cluster_id varchar(80) not null,
            primary_topic varchar(80) not null,
            subtopic varchar(120) null,
            status varchar(20) not null default 'PREVIEW',
            generated_issue_id bigint null references social_issues(id) on delete set null,
            mean_pairwise_similarity double precision null,
            min_pairwise_similarity double precision null,
            p10_pairwise_similarity double precision null,
            cluster_diameter double precision null,
            detected_subcluster_count integer not null default 1,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_issue_cluster_snapshots_status_check
                check (status in ('PREVIEW', 'GENERATING', 'GENERATED', 'REJECTED', 'FAILED')),
            constraint social_issue_cluster_snapshots_run_cluster_unique
                unique (cluster_run_id, cluster_id)
        )
        """
    )
    op.execute(
        """
        create table if not exists social_issue_cluster_snapshot_members (
            id bigserial primary key,
            cluster_snapshot_id bigint not null references social_issue_cluster_snapshots(id) on delete cascade,
            social_content_id bigint not null references social_contents(id) on delete cascade,
            embedding double precision[] not null,
            caption_clean text null,
            author_username varchar(255) null,
            published_at timestamptz null,
            primary_topic varchar(80) not null,
            subtopic varchar(120) null,
            cluster_probability double precision null,
            cluster_outlier_score double precision null,
            created_at timestamptz not null default now(),
            constraint social_issue_cluster_snapshot_members_unique
                unique (cluster_snapshot_id, social_content_id)
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_cluster_runs_latest
        on social_issue_cluster_runs (platform, assignment_version, embedding_model, embedding_version, created_at desc)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_cluster_snapshots_status
        on social_issue_cluster_snapshots (cluster_run_id, status, cluster_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_cluster_snapshot_members_content
        on social_issue_cluster_snapshot_members (social_content_id)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_issue_cluster_snapshot_members_content")
    op.execute("drop index if exists idx_social_issue_cluster_snapshots_status")
    op.execute("drop index if exists idx_social_issue_cluster_runs_latest")
    op.execute("drop table if exists social_issue_cluster_snapshot_members")
    op.execute("drop table if exists social_issue_cluster_snapshots")
    op.execute("drop table if exists social_issue_cluster_runs")
