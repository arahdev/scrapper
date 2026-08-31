from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260831_0080"
down_revision = "20260831_0079"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table social_comment_cluster_runs
        add column if not exists cluster_groups jsonb not null default '[]'::jsonb
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table social_comment_cluster_runs
        drop column if exists cluster_groups
        """
    )
