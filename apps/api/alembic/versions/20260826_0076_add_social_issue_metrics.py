from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260826_0076"
down_revision = "20260825_0075"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_issue_metrics (
            issue_id bigint not null,
            platform varchar(50) not null,
            current_window_count integer not null default 0,
            previous_window_count integer not null default 0,
            absolute_growth integer not null default 0,
            growth_rate numeric(12, 6) not null default 0,
            growth_level varchar(20) not null default 'STABLE',
            growth_score numeric(7, 6) not null default 0,
            volume_score numeric(7, 6) not null default 0,
            engagement_score numeric(7, 6) not null default 0,
            recency_score numeric(7, 6) not null default 0,
            current_window_engagement bigint not null default 0,
            priority_score numeric(6, 2) not null default 0,
            calculated_at timestamptz not null default now(),
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            primary key (issue_id, platform),
            constraint social_issue_metrics_issue_id_fkey
                foreign key (issue_id) references social_issues(id) on delete cascade,
            constraint social_issue_metrics_counts_check
                check (current_window_count >= 0 and previous_window_count >= 0),
            constraint social_issue_metrics_growth_level_check
                check (growth_level in ('RAPID', 'RISING', 'STABLE', 'DECLINING')),
            constraint social_issue_metrics_component_scores_check
                check (
                    growth_score between 0 and 1
                    and volume_score between 0 and 1
                    and engagement_score between 0 and 1
                    and recency_score between 0 and 1
                    and priority_score between 0 and 100
                )
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_metrics_recommended
        on social_issue_metrics (
            platform,
            growth_level,
            priority_score desc,
            calculated_at desc
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_metrics_sorting
        on social_issue_metrics (
            platform,
            growth_rate desc,
            current_window_count desc,
            current_window_engagement desc,
            priority_score desc
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_contents_platform_published_at
        on social_contents (platform, published_at)
        """
    )
    op.execute(
        """
        insert into social_issue_metrics (
            issue_id, platform, calculated_at, created_at, updated_at
        )
        select distinct ass.issue_id, c.platform, now(), now(), now()
        from social_content_issue_assignments ass
        join social_contents c on c.id = ass.social_content_id
        join social_issues si on si.id = ass.issue_id
        where ass.assignment_status = 'ASSIGNED'
          and ass.issue_id is not null
          and si.status <> 'DELETED'
        on conflict (issue_id, platform) do nothing
        """
    )
    op.execute(
        """
        create unique index if not exists idx_pipeline_runs_cycle_issue_metrics_once
        on pipeline_runs (cycle_id)
        where cycle_id is not null
          and job_type = 'issue_metrics_refresh'
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_pipeline_runs_cycle_issue_metrics_once")
    op.execute("drop index if exists idx_social_contents_platform_published_at")
    op.execute("drop index if exists idx_social_issue_metrics_sorting")
    op.execute("drop index if exists idx_social_issue_metrics_recommended")
    op.execute("drop table if exists social_issue_metrics")
