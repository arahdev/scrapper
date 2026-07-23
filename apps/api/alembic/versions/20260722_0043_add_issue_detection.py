from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260722_0043"
down_revision = "20260720_0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists issues (
            id bigserial primary key,
            name varchar(180) not null,
            category varchar(80) not null,
            summary text not null,
            primary_topic varchar(60) not null,
            subtopic varchar(60) null,
            centroid_embedding double precision[] not null,
            status varchar(20) not null default 'ACTIVE',
            first_seen_at timestamptz not null,
            last_seen_at timestamptz not null,
            content_count integer not null default 0,
            prompt_version varchar(40) not null,
            merged_into_issue_id bigint null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint issues_status_check
                check (status in ('ACTIVE', 'COOLING_DOWN', 'CLOSED', 'MERGED', 'SPLIT')),
            constraint issues_content_count_check
                check (content_count >= 0),
            constraint issues_merged_into_issue_id_fkey
                foreign key (merged_into_issue_id) references issues(id) on delete set null
        )
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists embedding_status varchar(20) null,
            add column if not exists embedding_model varchar(120) null,
            add column if not exists embedding_version varchar(40) null,
            add column if not exists embedding double precision[] null,
            add column if not exists issue_assignment_status varchar(20) null,
            add column if not exists issue_id bigint null,
            add column if not exists issue_similarity numeric(7, 6) null,
            add column if not exists cluster_id varchar(80) null,
            add column if not exists issue_assignment_version varchar(40) null
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add constraint social_contents_embedding_status_check
            check (
                embedding_status is null
                or embedding_status in ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')
            )
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add constraint social_contents_issue_assignment_status_check
            check (
                issue_assignment_status is null
                or issue_assignment_status in ('PENDING', 'ASSIGNED', 'LOW_CONFIDENCE', 'FAILED')
            )
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add constraint social_contents_issue_similarity_check
            check (issue_similarity is null or issue_similarity between 0 and 1)
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            add constraint social_contents_issue_id_fkey
            foreign key (issue_id) references issues(id) on delete set null
        """
    )
    op.execute(
        """
        create index if not exists idx_issues_topic_status_last_seen
        on issues (primary_topic, status, last_seen_at)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_contents_issue_detection_pending_embedding
        on social_contents (platform, embedding_status, issue_assignment_status, id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_contents_issue_detection_cluster
        on social_contents (embedding_status, issue_assignment_status, issue_id, published_at)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_contents_issue_id
        on social_contents (issue_id)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_contents_issue_id")
    op.execute("drop index if exists idx_social_contents_issue_detection_cluster")
    op.execute("drop index if exists idx_social_contents_issue_detection_pending_embedding")
    op.execute("drop index if exists idx_issues_topic_status_last_seen")
    op.execute(
        """
        alter table if exists social_contents
            drop constraint if exists social_contents_issue_id_fkey
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop constraint if exists social_contents_issue_similarity_check
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop constraint if exists social_contents_issue_assignment_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop constraint if exists social_contents_embedding_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop column if exists issue_assignment_version,
            drop column if exists cluster_id,
            drop column if exists issue_similarity,
            drop column if exists issue_id,
            drop column if exists issue_assignment_status,
            drop column if exists embedding,
            drop column if exists embedding_version,
            drop column if exists embedding_model,
            drop column if exists embedding_status
        """
    )
    op.execute("drop table if exists issues")
