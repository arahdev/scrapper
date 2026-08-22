from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260822_0072"
down_revision = "20260821_0071"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            add column if not exists geo_context jsonb null
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            add constraint social_target_accounts_geo_context_object_check
            check (geo_context is null or jsonb_typeof(geo_context) = 'object')
            not valid
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            validate constraint social_target_accounts_geo_context_object_check
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists social_target_accounts_geo_context_object_check
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop column if exists geo_context
        """
    )
