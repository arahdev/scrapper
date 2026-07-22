from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260723_0046"
down_revision = "20260722_0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table if exists issues rename to social_issues")
    op.execute("alter index if exists idx_issues_topic_status_last_seen rename to idx_social_issues_topic_status_last_seen")
    op.execute(
        """
        alter table if exists social_issues
            rename constraint issues_merged_into_issue_id_fkey to social_issues_merged_into_issue_id_fkey
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            rename constraint social_issues_merged_into_issue_id_fkey to issues_merged_into_issue_id_fkey
        """
    )
    op.execute("alter index if exists idx_social_issues_topic_status_last_seen rename to idx_issues_topic_status_last_seen")
    op.execute("alter table if exists social_issues rename to issues")
