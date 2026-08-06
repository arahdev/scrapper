from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260728_0055"
down_revision = "20260724_0054"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_enrichments
            add column if not exists main_entity varchar(180) null,
            add column if not exists location varchar(180) null,
            add column if not exists event_date date null
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_result_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add constraint social_content_enrichments_result_check
            check (
                enrichment_status in ('PENDING', 'PROCESSING', 'FAILED')
                or (
                    enrichment_status = 'SKIPPED'
                    and should_enrich = false
                    and skip_reason is not null
                    and primary_topic is null
                    and subtopic is null
                    and main_entity is null
                    and location is null
                    and event_date is null
                )
                or (
                    enrichment_status = 'DONE'
                    and should_enrich = true
                    and skip_reason is null
                    and primary_topic is not null
                    and subtopic is not null
                )
            )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_result_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add constraint social_content_enrichments_result_check
            check (
                enrichment_status in ('PENDING', 'PROCESSING', 'FAILED')
                or (
                    enrichment_status = 'SKIPPED'
                    and should_enrich = false
                    and skip_reason is not null
                    and primary_topic is null
                    and subtopic is null
                )
                or (
                    enrichment_status = 'DONE'
                    and should_enrich = true
                    and skip_reason is null
                    and primary_topic is not null
                    and subtopic is not null
                )
            )
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop column if exists event_date,
            drop column if exists location,
            drop column if exists main_entity
        """
    )
