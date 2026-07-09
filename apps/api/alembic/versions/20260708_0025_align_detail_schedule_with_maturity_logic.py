from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260708_0025"
down_revision = "20260708_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        update social_contents
        set next_detail_crawl_at = case
                when published_at is null then now() + interval '30 minutes'
                when published_at + interval '6 hours' > now() then published_at + interval '6 hours'
                when coalesce(is_engagement_final, false) = true then coalesce(next_detail_crawl_at, now() + interval '7 days')
                when now() - published_at <= interval '1 day' then now() + interval '6 hours'
                when now() - published_at <= interval '3 days' then now() + interval '12 hours'
                when now() - published_at <= interval '7 days' then now() + interval '24 hours'
                else now() + interval '7 days'
            end,
            next_comment_crawl_at = case
                when coalesce(comment_count, 0) = 0 then null
                when published_at is null then null
                when last_comment_crawled_at is null
                     and coalesce(comment_status, 'WAITING') not in ('PARTIAL', 'DONE')
                then case
                    when published_at + interval '6 hours' <= now() then now()
                    else published_at + interval '6 hours'
                end
                else next_comment_crawl_at
            end
        """
    )
    op.execute("drop index if exists idx_social_contents_detail_due")
    op.execute(
        """
        create index if not exists idx_social_contents_detail_due
        on social_contents (platform, detail_status, maturity_status, mature_at, next_detail_crawl_at)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_contents_detail_due")
    op.execute(
        """
        create index if not exists idx_social_contents_detail_due
        on social_contents (platform, detail_status, next_detail_crawl_at)
        """
    )
    op.execute(
        """
        update social_contents
        set next_detail_crawl_at = coalesce(next_detail_crawl_at, coalesce(first_discovered_at, created_at, now()) + interval '6 hours'),
            next_comment_crawl_at = case
                when coalesce(comment_count, 0) = 0 then null
                when last_comment_crawled_at is null
                     and coalesce(comment_status, 'WAITING') not in ('PARTIAL', 'DONE')
                then case
                    when published_at is null then
                        case
                            when coalesce(first_discovered_at, created_at, now()) + interval '6 hours' <= now()
                            then now()
                            else coalesce(first_discovered_at, created_at, now()) + interval '6 hours'
                        end
                    when published_at + interval '6 hours' <= now() then now()
                    else published_at + interval '6 hours'
                end
                else next_comment_crawl_at
            end
        """
    )
