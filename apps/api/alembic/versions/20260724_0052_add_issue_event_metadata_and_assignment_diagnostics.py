from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260724_0052"
down_revision = "20260723_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            add column if not exists event_type varchar(80) null,
            add column if not exists main_entity varchar(180) null,
            add column if not exists location varchar(180) null,
            add column if not exists event_date date null,
            add column if not exists canonical_event_summary text null
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add column if not exists similarity_source varchar(40) null,
            add column if not exists event_consistency_status varchar(20) null,
            add column if not exists event_consistency_reasons jsonb null
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add constraint social_content_issue_assignments_similarity_source_check
            check (
                similarity_source is null
                or similarity_source in (
                    'EXISTING_ISSUE_CENTROID',
                    'NEW_ISSUE_CANONICAL_REPRESENTATION',
                    'CLUSTER_CENTROID'
                )
            )
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add constraint social_content_issue_assignments_event_consistency_status_check
            check (
                event_consistency_status is null
                or event_consistency_status in (
                    'CONSISTENT',
                    'PARTIAL',
                    'UNKNOWN',
                    'INCONSISTENT'
                )
            )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop constraint if exists social_content_issue_assignments_event_consistency_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop constraint if exists social_content_issue_assignments_similarity_source_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop column if exists event_consistency_reasons,
            drop column if exists event_consistency_status,
            drop column if exists similarity_source
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            drop column if exists canonical_event_summary,
            drop column if exists event_date,
            drop column if exists location,
            drop column if exists main_entity,
            drop column if exists event_type
        """
    )
