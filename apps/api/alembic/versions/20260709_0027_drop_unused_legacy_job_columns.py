from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260709_0027"
down_revision = "20260708_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            drop column if exists legacy_target_account_id
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            drop column if exists legacy_target_account_id
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            drop column if exists content_id
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists legacy_target_account_id bigint null
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            add column if not exists legacy_target_account_id bigint null
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            add column if not exists content_id bigint null references social_contents(id) on delete cascade
        """
    )
