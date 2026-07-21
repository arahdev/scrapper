from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260720_0041"
down_revision = "20260720_0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists caption_clean text null
        """
    )
    op.execute(
        """
        update social_contents
        set caption_clean = caption
        where caption_clean is null
          and caption is not null
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            drop column if exists caption_clean
        """
    )
