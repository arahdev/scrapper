from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260723_0049"
down_revision = "20260723_0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_pipeline_executions
            rename to pipeline_runs
        """
    )
    op.execute(
        """
        alter table if exists social_pipeline_statuses
            rename to pipeline_statuses
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_jobs
            rename to content_crawl_jobs
        """
    )
    op.execute(
        """
        alter table if exists social_extraction_configs
            rename to content_crawl_configs
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichment_configs
            rename to content_enrichment_configs
        """
    )
    op.execute(
        """
        alter table if exists social_issue_detection_jobs
            rename to issue_detection_jobs
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists issue_detection_jobs
            rename to social_issue_detection_jobs
        """
    )
    op.execute(
        """
        alter table if exists content_enrichment_configs
            rename to social_content_enrichment_configs
        """
    )
    op.execute(
        """
        alter table if exists content_crawl_configs
            rename to social_extraction_configs
        """
    )
    op.execute(
        """
        alter table if exists content_crawl_jobs
            rename to social_extraction_jobs
        """
    )
    op.execute(
        """
        alter table if exists pipeline_statuses
            rename to social_pipeline_statuses
        """
    )
    op.execute(
        """
        alter table if exists pipeline_runs
            rename to social_pipeline_executions
        """
    )
