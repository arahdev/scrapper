from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260715_0038"
down_revision = "20260714_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            add column if not exists profile_picture_url text null,
            add column if not exists post_count integer null,
            add column if not exists follower_count integer null,
            add column if not exists following_count integer null,
            add column if not exists profile_description text null
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            drop column if exists profile_description,
            drop column if exists following_count,
            drop column if exists follower_count,
            drop column if exists post_count,
            drop column if exists profile_picture_url
        """
    )
