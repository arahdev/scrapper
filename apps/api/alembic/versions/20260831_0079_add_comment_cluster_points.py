from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260831_0079"
down_revision = "20260831_0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_comment_cluster_runs (
            id bigserial primary key,
            content_id bigint not null,
            platform varchar(40) not null,
            clustering_version varchar(80) not null,
            source_signature varchar(64) not null,
            valid_embedding_count integer not null default 0,
            embedding_dimension integer null,
            cluster_count integer not null default 0,
            clustered_comments integer not null default 0,
            noise_comments integer not null default 0,
            cluster_groups jsonb not null default '[]'::jsonb,
            status varchar(20) not null default 'SUCCEEDED',
            error_message text null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_comment_cluster_runs_content_id_fkey
                foreign key (content_id) references social_contents(id) on delete cascade,
            constraint social_comment_cluster_runs_status_check
                check (status in ('SUCCEEDED', 'FAILED')),
            constraint social_comment_cluster_runs_counts_check
                check (
                    valid_embedding_count >= 0
                    and cluster_count >= 0
                    and clustered_comments >= 0
                    and noise_comments >= 0
                ),
            constraint social_comment_cluster_runs_cache_key
                unique (content_id, clustering_version, source_signature)
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_comment_cluster_runs_content_latest
        on social_comment_cluster_runs (content_id, clustering_version, updated_at desc)
        """
    )
    op.execute(
        """
        create table if not exists social_comment_cluster_points (
            id bigserial primary key,
            run_id bigint not null,
            content_id bigint not null,
            comment_id bigint not null,
            cluster_label integer not null,
            x double precision not null,
            y double precision not null,
            created_at timestamptz not null default now(),
            constraint social_comment_cluster_points_run_id_fkey
                foreign key (run_id) references social_comment_cluster_runs(id) on delete cascade,
            constraint social_comment_cluster_points_content_id_fkey
                foreign key (content_id) references social_contents(id) on delete cascade,
            constraint social_comment_cluster_points_comment_id_fkey
                foreign key (comment_id) references social_comments(id) on delete cascade,
            constraint social_comment_cluster_points_comment_once
                unique (run_id, comment_id)
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_comment_cluster_points_run_label
        on social_comment_cluster_points (run_id, cluster_label)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_comment_cluster_points_run_label")
    op.execute("drop table if exists social_comment_cluster_points")
    op.execute("drop index if exists idx_social_comment_cluster_runs_content_latest")
    op.execute("drop table if exists social_comment_cluster_runs")
