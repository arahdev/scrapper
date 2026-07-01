from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260630_0008"
down_revision = "20260630_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create unique index if not exists
            social_extraction_configs_platform_mode_name_unique_idx
        on social_extraction_configs (
            platform,
            extraction_mode,
            lower(trim(name))
        )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        drop index if exists social_extraction_configs_platform_mode_name_unique_idx
        """
    )
