from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260807_0065"
down_revision = "20260806_0064"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        update social_content_enrichments e
        set event_date = c.published_at::date,
            updated_at = now()
        from social_contents c
        where c.id = e.social_content_id
          and e.should_enrich = true
          and e.event_date is null
          and c.published_at is not null
        """
    )


def downgrade() -> None:
    # Irreversible safely: after backfill, event_date is indistinguishable from a
    # legitimate LLM-produced date that matched published_at.
    pass
