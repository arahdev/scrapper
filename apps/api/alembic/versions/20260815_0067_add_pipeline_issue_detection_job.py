from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260815_0067"
down_revision = "20260809_0066"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create unique index if not exists idx_pipeline_runs_cycle_issue_detection_once
        on pipeline_runs (cycle_id)
        where cycle_id is not null
          and job_type = 'issue_detection'
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_pipeline_runs_cycle_issue_detection_once")
