from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260714_0033"
down_revision = "20260713_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table social_pipeline_statuses
        add column if not exists auto_payload_json jsonb null
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table social_pipeline_statuses
        drop column if exists auto_payload_json
        """
    )
