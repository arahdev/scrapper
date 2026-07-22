from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260722_0045"
down_revision = "20260722_0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_content_issue_assignments (
            id bigserial primary key,
            social_content_id bigint not null,
            assignment_version varchar(40) not null,
            assignment_status varchar(20) not null default 'PENDING',
            issue_id bigint null,
            similarity numeric(7, 6) null,
            cluster_id varchar(80) null,
            assigned_at timestamptz null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_content_issue_assignments_social_content_id_fkey
                foreign key (social_content_id) references social_contents(id) on delete cascade,
            constraint social_content_issue_assignments_issue_id_fkey
                foreign key (issue_id) references issues(id) on delete set null,
            constraint social_content_issue_assignments_status_check
                check (assignment_status in ('PENDING', 'ASSIGNED', 'LOW_CONFIDENCE', 'FAILED')),
            constraint social_content_issue_assignments_similarity_check
                check (similarity is null or similarity between 0 and 1),
            constraint social_content_issue_assignments_content_version_key
                unique (social_content_id, assignment_version)
        )
        """
    )
    op.execute(
        """
        insert into social_content_issue_assignments (
            social_content_id, assignment_version, assignment_status, issue_id,
            similarity, cluster_id, assigned_at, created_at, updated_at
        )
        select
            id,
            coalesce(issue_assignment_version, 'issue-assignment-v1'),
            coalesce(issue_assignment_status, 'PENDING'),
            issue_id,
            issue_similarity,
            cluster_id,
            case when issue_assignment_status = 'ASSIGNED' then updated_at else null end,
            now(),
            now()
        from social_contents
        where issue_assignment_status is not null
           or issue_id is not null
           or issue_similarity is not null
           or cluster_id is not null
           or issue_assignment_version is not null
        on conflict (social_content_id, assignment_version) do update
        set assignment_status = excluded.assignment_status,
            issue_id = excluded.issue_id,
            similarity = excluded.similarity,
            cluster_id = excluded.cluster_id,
            assigned_at = excluded.assigned_at,
            updated_at = excluded.updated_at
        """
    )
    op.execute("drop index if exists idx_social_contents_issue_id")
    op.execute("drop index if exists idx_social_contents_issue_detection_cluster")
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
            drop column if exists issue_assignment_version,
            drop column if exists cluster_id,
            drop column if exists issue_similarity,
            drop column if exists issue_id,
            drop column if exists issue_assignment_status
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_issue_assignments_candidate
        on social_content_issue_assignments (assignment_version, assignment_status, issue_id, social_content_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_issue_assignments_cluster
        on social_content_issue_assignments (assignment_version, cluster_id, assignment_status)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_issue_assignments_issue_id
        on social_content_issue_assignments (issue_id)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_content_issue_assignments_issue_id")
    op.execute("drop index if exists idx_social_content_issue_assignments_cluster")
    op.execute("drop index if exists idx_social_content_issue_assignments_candidate")
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists issue_assignment_status varchar(20) null,
            add column if not exists issue_id bigint null,
            add column if not exists issue_similarity numeric(7, 6) null,
            add column if not exists cluster_id varchar(80) null,
            add column if not exists issue_assignment_version varchar(40) null
        """
    )
    op.execute(
        """
        update social_contents c
        set issue_assignment_status = a.assignment_status,
            issue_id = a.issue_id,
            issue_similarity = a.similarity,
            cluster_id = a.cluster_id,
            issue_assignment_version = a.assignment_version
        from social_content_issue_assignments a
        where a.social_content_id = c.id
          and a.id = (
              select a2.id
              from social_content_issue_assignments a2
              where a2.social_content_id = c.id
              order by a2.updated_at desc, a2.id desc
              limit 1
          )
        """
    )
    op.execute("drop table if exists social_content_issue_assignments")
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
        create index if not exists idx_social_contents_issue_detection_cluster
        on social_contents (issue_assignment_status, issue_id, published_at)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_contents_issue_id
        on social_contents (issue_id)
        """
    )
