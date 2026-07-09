from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260709_0029"
down_revision = "20260709_0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        update social_contents
        set external_id = concat(target_account_id, '-', shortcode)
        where target_account_id is not null
          and coalesce(shortcode, '') <> ''
          and coalesce(external_id, '') = ''
        """
    )
    op.execute(
        """
        delete from social_contents a
        using social_contents b
        where a.id < b.id
          and a.platform = b.platform
          and a.external_id = b.external_id
          and a.external_id is not null
        """
    )
    op.execute(
        """
        alter table social_contents
            drop constraint if exists social_contents_platform_content_url_key
        """
    )
    op.execute(
        """
        alter table social_contents
            add constraint social_contents_platform_external_id_key unique (platform, external_id)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table social_contents
            drop constraint if exists social_contents_platform_external_id_key
        """
    )
    op.execute(
        """
        alter table social_contents
            add constraint social_contents_platform_content_url_key unique (platform, content_url)
        """
    )
