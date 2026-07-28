from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260728_0057"
down_revision = "20260728_0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_issues
            add column if not exists related_entities jsonb not null default '[]'::jsonb,
            add column if not exists primary_location varchar(180) null,
            add column if not exists locations jsonb not null default '[]'::jsonb,
            add column if not exists event_start_date date null,
            add column if not exists event_end_date date null,
            add column if not exists canonical_embedding double precision[] null,
            add column if not exists member_count integer not null default 0
        """
    )
    op.execute(
        """
        update social_issues
        set primary_location = coalesce(primary_location, location),
            event_start_date = coalesce(event_start_date, event_date),
            event_end_date = coalesce(event_end_date, event_date),
            canonical_embedding = coalesce(canonical_embedding, centroid_embedding),
            member_count = greatest(member_count, content_count)
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            add constraint social_issues_member_count_check
            check (member_count >= 0)
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add column if not exists relation_type varchar(30) null,
            add column if not exists shared_case_anchors jsonb null,
            add column if not exists assignment_reason text null
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add constraint social_content_issue_assignments_relation_type_check
            check (
                relation_type is null
                or relation_type in ('CORE_EVENT', 'RELATED_UPDATE', 'LOW_CONFIDENCE', 'REJECTED')
            )
        """
    )
    op.execute(
        """
        create table if not exists social_issue_merge_history (
            id bigserial primary key,
            survivor_issue_id bigint not null references social_issues(id) on delete cascade,
            source_issue_id bigint not null references social_issues(id) on delete cascade,
            decision varchar(30) not null,
            merge_score numeric(7, 6) null,
            shared_case_anchors jsonb not null default '[]'::jsonb,
            conflict_reasons jsonb not null default '[]'::jsonb,
            reason text null,
            created_at timestamptz not null default now(),
            constraint social_issue_merge_history_decision_check
                check (decision in ('AUTO_MERGE', 'MERGE_CANDIDATE', 'DO_NOT_MERGE'))
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issues_scope_status_topic
        on social_issues (status, primary_topic, subtopic, issue_scope, last_seen_at desc)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_merge_history_source
        on social_issue_merge_history (source_issue_id, survivor_issue_id, created_at desc)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_issue_merge_history_source")
    op.execute("drop index if exists idx_social_issues_scope_status_topic")
    op.execute("drop table if exists social_issue_merge_history")
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop constraint if exists social_content_issue_assignments_relation_type_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop column if exists assignment_reason,
            drop column if exists shared_case_anchors,
            drop column if exists relation_type
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            drop constraint if exists social_issues_member_count_check
        """
    )
    op.execute(
        """
        alter table if exists social_issues
            drop column if exists member_count,
            drop column if exists canonical_embedding,
            drop column if exists event_end_date,
            drop column if exists event_start_date,
            drop column if exists locations,
            drop column if exists primary_location,
            drop column if exists related_entities
        """
    )
