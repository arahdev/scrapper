from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260723_0047"
down_revision = "20260723_0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            add column if not exists issue_scope varchar(20) not null default 'SPECIFIC'
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            add constraint social_issues_scope_check
            check (issue_scope in ('SPECIFIC', 'GENERAL'))
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            drop column if exists summary,
            drop column if exists category
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            add column if not exists category varchar(80) not null default '',
            add column if not exists summary text not null default ''
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            drop constraint if exists social_issues_scope_check
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            drop column if exists issue_scope
        """
    )
