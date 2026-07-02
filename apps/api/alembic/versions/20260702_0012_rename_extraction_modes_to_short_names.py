from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0012"
down_revision = "20260702_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        update social_extraction_configs
        set extraction_mode = case extraction_mode
            when 'instagram_profile_posts' then 'post'
            when 'instagram_post_captions' then 'caption'
            when 'instagram_post_comments' then 'comment'
            when 'generic' then 'comment'
            else extraction_mode
        end
        where extraction_mode in (
            'instagram_profile_posts',
            'instagram_post_captions',
            'instagram_post_comments',
            'generic'
        )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        update social_extraction_configs
        set extraction_mode = case extraction_mode
            when 'post' then 'instagram_profile_posts'
            when 'caption' then 'instagram_post_captions'
            when 'comment' then 'generic'
            else extraction_mode
        end
        where extraction_mode in ('post', 'caption', 'comment')
        """
    )
