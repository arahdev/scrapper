from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260728_0059"
down_revision = "20260728_0058"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_issue_cluster_runs
            drop constraint if exists social_issue_cluster_runs_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_issue_cluster_runs
            add constraint social_issue_cluster_runs_status_check
            check (status in ('READY', 'GENERATING', 'GENERATED', 'COMMITTED', 'FAILED'))
        """
    )
    op.execute(
        """
        alter table if exists social_issue_cluster_snapshots
            drop constraint if exists social_issue_cluster_snapshots_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_issue_cluster_snapshots
            add constraint social_issue_cluster_snapshots_status_check
            check (
                status in (
                    'PREVIEW', 'GENERATING', 'GENERATED', 'REJECTED', 'FAILED',
                    'ALREADY_PREVIEWED', 'PREVIOUSLY_REJECTED', 'ALREADY_PROCESSED'
                )
            )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_issue_cluster_snapshots
            drop constraint if exists social_issue_cluster_snapshots_status_check
        """
    )
    op.execute(
        """
        update social_issue_cluster_snapshots
        set status = 'PREVIEW'
        where status in ('ALREADY_PREVIEWED', 'PREVIOUSLY_REJECTED', 'ALREADY_PROCESSED')
        """
    )
    op.execute(
        """
        alter table if exists social_issue_cluster_snapshots
            add constraint social_issue_cluster_snapshots_status_check
            check (status in ('PREVIEW', 'GENERATING', 'GENERATED', 'REJECTED', 'FAILED'))
        """
    )
    op.execute(
        """
        alter table if exists social_issue_cluster_runs
            drop constraint if exists social_issue_cluster_runs_status_check
        """
    )
    op.execute(
        """
        update social_issue_cluster_runs
        set status = 'GENERATED'
        where status = 'COMMITTED'
        """
    )
    op.execute(
        """
        alter table if exists social_issue_cluster_runs
            add constraint social_issue_cluster_runs_status_check
            check (status in ('READY', 'GENERATING', 'GENERATED', 'FAILED'))
        """
    )
