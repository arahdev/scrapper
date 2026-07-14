from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260714_0037"
down_revision = "20260714_0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            add column if not exists account_type text
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists social_target_accounts_account_type_check
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            add constraint social_target_accounts_account_type_check
            check (
                account_type is null
                or account_type in (
                    'MEDIA',
                    'GOVERNMENT',
                    'POLITICIAN',
                    'PUBLIC_FIGURE',
                    'BRAND',
                    'COMPANY',
                    'ORGANIZATION',
                    'COMMUNITY',
                    'ACADEMIC',
                    'INFLUENCER',
                    'NGO'
                )
            )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists social_target_accounts_account_type_check
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop column if exists account_type
        """
    )
