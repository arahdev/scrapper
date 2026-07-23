from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260722_0044"
down_revision = "20260722_0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_content_embeddings (
            id bigserial primary key,
            social_content_id bigint not null,
            embedding_status varchar(20) not null default 'PENDING',
            embedding_model varchar(120) not null,
            embedding_version varchar(40) not null,
            embedding double precision[] null,
            error_message text null,
            processed_at timestamptz null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_content_embeddings_social_content_id_fkey
                foreign key (social_content_id) references social_contents(id) on delete cascade,
            constraint social_content_embeddings_status_check
                check (embedding_status in ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
            constraint social_content_embeddings_content_model_version_key
                unique (social_content_id, embedding_model, embedding_version)
        )
        """
    )
    op.execute(
        """
        insert into social_content_embeddings (
            social_content_id, embedding_status, embedding_model, embedding_version,
            embedding, processed_at, created_at, updated_at
        )
        select
            id,
            coalesce(embedding_status, 'PENDING'),
            coalesce(embedding_model, 'intfloat/multilingual-e5-small'),
            coalesce(embedding_version, 'issue-embedding-v1'),
            embedding,
            case when embedding_status = 'COMPLETED' then updated_at else null end,
            now(),
            now()
        from social_contents
        where embedding_status is not null
           or embedding is not null
        on conflict (social_content_id, embedding_model, embedding_version) do update
        set embedding_status = excluded.embedding_status,
            embedding = excluded.embedding,
            processed_at = excluded.processed_at,
            updated_at = excluded.updated_at
        """
    )
    op.execute("drop index if exists idx_social_contents_issue_detection_pending_embedding")
    op.execute("drop index if exists idx_social_contents_issue_detection_cluster")
    op.execute(
        """
        alter table if exists social_contents
            drop constraint if exists social_contents_embedding_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop column if exists embedding,
            drop column if exists embedding_version,
            drop column if exists embedding_model,
            drop column if exists embedding_status
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_embeddings_candidate
        on social_content_embeddings (embedding_model, embedding_version, embedding_status, social_content_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_contents_issue_detection_cluster
        on social_contents (issue_assignment_status, issue_id, published_at)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_contents_issue_detection_cluster")
    op.execute("drop index if exists idx_social_content_embeddings_candidate")
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists embedding_status varchar(20) null,
            add column if not exists embedding_model varchar(120) null,
            add column if not exists embedding_version varchar(40) null,
            add column if not exists embedding double precision[] null
        """
    )
    op.execute(
        """
        update social_contents c
        set embedding_status = e.embedding_status,
            embedding_model = e.embedding_model,
            embedding_version = e.embedding_version,
            embedding = e.embedding
        from social_content_embeddings e
        where e.social_content_id = c.id
          and e.id = (
              select e2.id
              from social_content_embeddings e2
              where e2.social_content_id = c.id
              order by e2.updated_at desc, e2.id desc
              limit 1
          )
        """
    )
    op.execute("drop table if exists social_content_embeddings")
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
