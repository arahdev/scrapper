from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260630_0003"
down_revision = "20260630_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table if exists social_contents add column if not exists media_url text")


def downgrade() -> None:
    op.execute("alter table if exists social_contents drop column if exists media_url")
