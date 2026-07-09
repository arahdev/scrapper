from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260703_0019"
down_revision = "20260702_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists first_discovered_at timestamptz default now()
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists last_seen_at timestamptz default now()
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists next_detail_crawl_at timestamptz null
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists next_comment_crawl_at timestamptz null
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists last_detail_crawled_at timestamptz null
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists last_comment_crawled_at timestamptz null
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists comments_collected_count integer not null default 0
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists is_engagement_final boolean not null default false
        """
    )
    op.execute(
        """
        update social_contents
        set detail_status = coalesce(nullif(detail_status, ''), 'WAITING'),
            comment_status = coalesce(nullif(comment_status, ''), 'WAITING'),
            first_discovered_at = coalesce(first_discovered_at, created_at, now()),
            last_seen_at = coalesce(last_seen_at, updated_at, created_at, now()),
            next_detail_crawl_at = coalesce(
                next_detail_crawl_at,
                coalesce(first_discovered_at, created_at, now()) + interval '6 hours'
            ),
            next_comment_crawl_at = coalesce(
                next_comment_crawl_at,
                coalesce(first_discovered_at, created_at, now()) + interval '6 hours'
            ),
            comments_collected_count = coalesce(comments_collected_count, 0),
            is_engagement_final = coalesce(is_engagement_final, false)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_contents_detail_due
        on social_contents (platform, detail_status, next_detail_crawl_at)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_contents_comment_due
        on social_contents (platform, detail_status, comment_status, next_comment_crawl_at)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_contents_comment_due")
    op.execute("drop index if exists idx_social_contents_detail_due")
    op.execute(
        "alter table if exists social_contents drop column if exists is_engagement_final"
    )
    op.execute(
        "alter table if exists social_contents drop column if exists comments_collected_count"
    )
    op.execute(
        "alter table if exists social_contents drop column if exists last_comment_crawled_at"
    )
    op.execute(
        "alter table if exists social_contents drop column if exists last_detail_crawled_at"
    )
    op.execute(
        "alter table if exists social_contents drop column if exists next_comment_crawl_at"
    )
    op.execute(
        "alter table if exists social_contents drop column if exists next_detail_crawl_at"
    )
