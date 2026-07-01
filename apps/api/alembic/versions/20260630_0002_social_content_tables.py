from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260630_0002"
down_revision = "20260630_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_contents (
            id bigserial primary key,
            platform varchar(50) not null,
            target_account_id bigint not null,
            external_id varchar(255),
            shortcode varchar(255),
            content_url text not null,
            content_type varchar(50),
            media_type varchar(50),
            author_username varchar(255),
            caption text,
            like_count integer,
            comment_count integer,
            share_count integer,
            view_count integer,
            published_at timestamp null,
            detail_status varchar(50) default 'PENDING',
            comment_status varchar(50) default 'PENDING',
            raw_data jsonb,
            first_discovered_at timestamp default now(),
            last_seen_at timestamp default now(),
            created_at timestamp default now(),
            updated_at timestamp default now(),
            unique(platform, content_url)
        )
        """
    )
    op.execute(
        """
        create table if not exists social_comments (
            id bigserial primary key,
            platform varchar(50) not null,
            content_id bigint not null references social_contents(id) on delete cascade,
            comment_external_id varchar(255),
            parent_comment_id varchar(255),
            username varchar(255),
            comment_text text,
            like_count integer,
            reply_count integer,
            commented_at timestamp null,
            raw_data jsonb,
            created_at timestamp default now(),
            updated_at timestamp default now(),
            unique(content_id, comment_external_id)
        )
        """
    )
    op.execute(
        """
        create table if not exists social_extraction_jobs (
            id bigserial primary key,
            platform varchar(50) not null,
            job_type varchar(100) not null,
            target_account_id bigint null,
            content_id bigint null references social_contents(id) on delete cascade,
            status varchar(50) default 'PENDING',
            started_at timestamp null,
            finished_at timestamp null,
            retry_count integer default 0,
            error_message text,
            config_id bigint null,
            created_at timestamp default now(),
            updated_at timestamp default now()
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table if exists social_extraction_jobs")
    op.execute("drop table if exists social_comments")
    op.execute("drop table if exists social_contents")
