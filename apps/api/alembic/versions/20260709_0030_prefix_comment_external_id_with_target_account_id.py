from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260709_0030"
down_revision = "20260709_0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    raise NotImplementedError("Downgrade for prefixed comment_external_id is not supported.")
