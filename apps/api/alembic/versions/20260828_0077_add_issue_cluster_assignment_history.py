from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260828_0077"
down_revision = "20260826_0076"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_issue_cluster_assignment_history (
            id bigserial primary key,
            cluster_run_id uuid null references social_issue_cluster_runs(id) on delete set null,
            cluster_id varchar(80) not null,
            cluster_source varchar(30) not null default 'CLUSTER',
            candidate_issue_id bigint null references social_issues(id) on delete set null,
            final_issue_id bigint null references social_issues(id) on delete set null,
            decision varchar(30) not null,
            similarity numeric(7, 6) null,
            canonical_similarity numeric(7, 6) null,
            centroid_similarity numeric(7, 6) null,
            event_consistency_status varchar(20) null,
            event_consistency_reasons jsonb not null default '[]'::jsonb,
            shared_case_anchors jsonb not null default '[]'::jsonb,
            assignment_version varchar(80) not null,
            created_at timestamptz not null default now(),
            constraint social_issue_cluster_assignment_history_decision_check
                check (decision in ('REUSE_EXISTING', 'CREATE_NEW', 'REJECTED', 'LOW_CONFIDENCE')),
            constraint social_issue_cluster_assignment_history_source_check
                check (cluster_source in ('CLUSTER', 'MICRO_CLUSTER')),
            constraint social_issue_cluster_assignment_history_consistency_check
                check (
                    event_consistency_status is null
                    or event_consistency_status in ('CONSISTENT', 'PARTIAL', 'UNKNOWN', 'INCONSISTENT')
                ),
            constraint social_issue_cluster_assignment_history_similarity_check
                check (
                    (similarity is null or similarity between 0 and 1)
                    and (canonical_similarity is null or canonical_similarity between 0 and 1)
                    and (centroid_similarity is null or centroid_similarity between 0 and 1)
                )
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_cluster_assignment_history_cluster
        on social_issue_cluster_assignment_history (assignment_version, cluster_id, created_at desc)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_cluster_assignment_history_final_issue
        on social_issue_cluster_assignment_history (final_issue_id, created_at desc)
        where final_issue_id is not null
        """
    )
    op.execute(
        """
        create index if not exists idx_social_issue_cluster_assignment_history_candidate
        on social_issue_cluster_assignment_history (candidate_issue_id, created_at desc)
        where candidate_issue_id is not null
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_issue_cluster_assignment_history_candidate")
    op.execute("drop index if exists idx_social_issue_cluster_assignment_history_final_issue")
    op.execute("drop index if exists idx_social_issue_cluster_assignment_history_cluster")
    op.execute("drop table if exists social_issue_cluster_assignment_history")
