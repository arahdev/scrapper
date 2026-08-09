from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260806_0064"
down_revision = "20260730_0063"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists pipeline_runs
            add column if not exists cycle_id uuid null
        """
    )
    op.execute(
        """
        create index if not exists idx_pipeline_runs_cycle_status
        on pipeline_runs (cycle_id, job_type, status)
        where cycle_id is not null
        """
    )
    op.execute(
        """
        create unique index if not exists idx_pipeline_runs_cycle_content_enrichment_once
        on pipeline_runs (cycle_id)
        where cycle_id is not null
          and job_type = 'content_enrichment'
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_pipeline_runs_cycle_content_enrichment_once")
    op.execute("drop index if exists idx_pipeline_runs_cycle_status")
    op.execute(
        """
        alter table if exists pipeline_runs
            drop column if exists cycle_id
        """
    )
