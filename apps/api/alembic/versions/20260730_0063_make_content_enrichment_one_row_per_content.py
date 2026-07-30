from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260730_0063"
down_revision = "20260730_0062"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        delete from social_content_enrichments e
        using social_content_enrichments newer
        where e.social_content_id = newer.social_content_id
          and (
            newer.updated_at > e.updated_at
            or (
              newer.updated_at = e.updated_at
              and newer.id > e.id
            )
          )
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_social_content_config_key
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_social_content_prompt_model_key
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add constraint social_content_enrichments_social_content_id_key
            unique (social_content_id)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_social_content_id_key
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add constraint social_content_enrichments_social_content_config_key
            unique (social_content_id, config_id)
        """
    )
