from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260714_0036"
down_revision = "20260714_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_pipeline_executions
            add column if not exists target_account_id bigint null
        """
    )
    op.execute(
        """
        create index if not exists idx_social_pipeline_executions_platform_job_type_target_status
        on social_pipeline_executions (platform, job_type, target_account_id, status, created_at desc)
        where target_account_id is not null
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_pipeline_executions_platform_job_type_target_status")
    op.execute(
        """
        alter table if exists social_pipeline_executions
            drop column if exists target_account_id
        """
    )
