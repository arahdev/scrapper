from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260728_0056"
down_revision = "20260728_0055"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            drop constraint if exists social_issues_scope_check
        """
    )
    op.execute(
        """
        update social_issues
        set issue_scope = case
            when issue_scope = 'SPECIFIC' then 'SPECIFIC_EVENT'
            when issue_scope = 'GENERAL' then 'GENERAL_ISSUE'
            else issue_scope
        end
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            add constraint social_issues_scope_check
            check (
                issue_scope in (
                    'SPECIFIC_EVENT',
                    'ONGOING_CASE',
                    'EVENT_SERIES',
                    'GENERAL_ISSUE'
                )
            )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            drop constraint if exists social_issues_scope_check
        """
    )
    op.execute(
        """
        update social_issues
        set issue_scope = case
            when issue_scope = 'SPECIFIC_EVENT' then 'SPECIFIC'
            else 'GENERAL'
        end
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            add constraint social_issues_scope_check
            check (issue_scope in ('SPECIFIC', 'GENERAL'))
        """
    )
