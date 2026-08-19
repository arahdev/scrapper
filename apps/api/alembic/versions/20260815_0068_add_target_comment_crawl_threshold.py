from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260815_0068"
down_revision = "20260815_0067"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            add column if not exists comments_crawl_mode text,
            add column if not exists comments_min_count integer
        """
    )
    op.execute(
        """
        update social_target_accounts
        set comments_crawl_mode = 'ALL'
        where comments_crawl_mode is null
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            alter column comments_crawl_mode set default 'MIN_COMMENT_COUNT',
            alter column comments_crawl_mode set not null,
            alter column comments_min_count set default 500
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            add constraint social_target_accounts_comments_crawl_mode_check
            check (comments_crawl_mode in ('ALL', 'MIN_COMMENT_COUNT'))
            not valid
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            validate constraint social_target_accounts_comments_crawl_mode_check
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists social_target_accounts_comments_crawl_mode_check
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop column if exists comments_min_count,
            drop column if exists comments_crawl_mode
        """
    )
