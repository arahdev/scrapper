from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260728_0060"
down_revision = "20260728_0059"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            drop constraint if exists issues_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            add constraint issues_status_check
            check (status in ('ACTIVE', 'COOLING_DOWN', 'CLOSED', 'MERGED', 'SPLIT', 'DELETED'))
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            drop constraint if exists issues_status_check
        """
    )
    op.execute(
        """
        update social_issues
        set status = 'CLOSED'
        where status = 'DELETED'
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            add constraint issues_status_check
            check (status in ('ACTIVE', 'COOLING_DOWN', 'CLOSED', 'MERGED', 'SPLIT'))
        """
    )
