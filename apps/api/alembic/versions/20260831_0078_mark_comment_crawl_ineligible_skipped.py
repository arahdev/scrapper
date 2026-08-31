from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260831_0078"
down_revision = "20260828_0077"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        update social_contents
        set comment_status = 'DONE',
            comment_status_reason = 'no_comments',
            next_comment_crawl_at = null,
            updated_at = now()
        where last_comment_crawled_at is null
          and comment_count = 0
          and comment_status = any(array['WAITING', 'PENDING', 'SKIPPED']::text[])
        """
    )
    op.execute(
        """
        update social_contents
        set comment_status = 'SKIPPED',
            comment_status_reason = 'comment_count_unavailable',
            updated_at = now()
        where last_comment_crawled_at is null
          and comment_count is null
          and comment_status = any(array['WAITING', 'PENDING']::text[])
        """
    )
    op.execute(
        """
        update social_contents c
        set comment_status = 'SKIPPED',
            comment_status_reason = 'target_account_missing',
            updated_at = now()
        where c.last_comment_crawled_at is null
          and coalesce(c.comment_count, 0) > 0
          and c.comment_status = any(array['WAITING', 'PENDING']::text[])
          and not exists (
              select 1
              from social_target_accounts ta
              where ta.id = c.target_account_id
                and ta.platform = c.platform
          )
        """
    )
    op.execute(
        """
        update social_contents c
        set comment_status = 'SKIPPED',
            comment_status_reason = 'comment_crawl_disabled',
            updated_at = now()
        from social_target_accounts ta
        where c.target_account_id = ta.id
          and c.platform = ta.platform
          and c.last_comment_crawled_at is null
          and coalesce(c.comment_count, 0) > 0
          and c.comment_status = any(array['WAITING', 'PENDING']::text[])
          and coalesce(ta.comments_enabled, true) = false
        """
    )
    op.execute(
        """
        update social_contents c
        set comment_status = 'SKIPPED',
            comment_status_reason = 'below_min_comment_count',
            updated_at = now()
        from social_target_accounts ta
        where c.target_account_id = ta.id
          and c.platform = ta.platform
          and c.last_comment_crawled_at is null
          and coalesce(c.comment_count, 0) > 0
          and c.comment_status = any(array['WAITING', 'PENDING']::text[])
          and coalesce(ta.comments_enabled, true)
          and coalesce(ta.comments_crawl_mode, 'MIN_COMMENT_COUNT') = 'MIN_COMMENT_COUNT'
          and c.comment_count < coalesce(ta.comments_min_count, 500)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        update social_contents
        set comment_status = 'WAITING',
            comment_status_reason = null,
            updated_at = now()
        where last_comment_crawled_at is null
          and comment_status = 'SKIPPED'
          and comment_status_reason in (
              'comment_count_unavailable',
              'target_account_missing',
              'comment_crawl_disabled',
              'below_min_comment_count'
          )
        """
    )
