from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260630_0007"
down_revision = "20260630_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table if exists social_comments add column if not exists comment_url text")
    op.execute(
        "alter table if exists social_comments add column if not exists username_picture_url text"
    )


def downgrade() -> None:
    op.execute("alter table if exists social_comments drop column if exists username_picture_url")
    op.execute("alter table if exists social_comments drop column if exists comment_url")
