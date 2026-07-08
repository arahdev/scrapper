from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260708_0024"
down_revision = "20260703_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists maturity_status varchar(50) default 'UNKNOWN'
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists mature_at timestamptz null
        """
    )
    op.execute(
        """
        do $$
        begin
            if not exists (
                select 1
                from pg_constraint
                where conname = 'social_contents_maturity_status_check'
            ) then
                alter table social_contents
                    add constraint social_contents_maturity_status_check
                    check (maturity_status in ('UNKNOWN', 'IMMATURE', 'MATURE'));
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        update social_contents
        set mature_at = case
                when published_at is null then null
                else published_at + interval '6 hours'
            end,
            maturity_status = case
                when published_at is null then 'UNKNOWN'
                when published_at + interval '6 hours' <= now() then 'MATURE'
                else 'IMMATURE'
            end,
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
    op.execute("drop index if exists idx_social_contents_comment_due")
    op.execute(
        """
        create index if not exists idx_social_contents_comment_due
        on social_contents (
            platform, detail_status, maturity_status, comment_status, next_comment_crawl_at
        )
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_contents_comment_due")
    op.execute(
        """
        create index if not exists idx_social_contents_comment_due
        on social_contents (platform, detail_status, comment_status, next_comment_crawl_at)
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop constraint if exists social_contents_maturity_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop column if exists mature_at
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop column if exists maturity_status
        """
    )
