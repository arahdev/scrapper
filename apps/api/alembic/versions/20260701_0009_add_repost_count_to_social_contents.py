from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260701_0009"
down_revision = "20260630_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "alter table if exists social_contents add column if not exists repost_count integer"
    )


def downgrade() -> None:
    op.execute(
        "alter table if exists social_contents drop column if exists repost_count"
    )
