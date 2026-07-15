from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260715_0039"
down_revision = "20260715_0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_user (
            id bigserial primary key,
            platform varchar(50) not null,
            username varchar(255) not null,
            username_picture_url text null,
            created_at timestamp default now(),
            updated_at timestamp default now(),
            unique (platform, username)
        )
        """
    )
    op.execute(
        """
        alter table if exists social_comments
            add column if not exists social_user_id bigint null
        """
    )
    op.execute(
        """
        insert into social_user (platform, username, username_picture_url, created_at, updated_at)
        select distinct on (platform, username)
            platform,
            username,
            username_picture_url,
            coalesce(created_at, now()),
            coalesce(updated_at, now())
        from social_comments
        where coalesce(username, '') <> ''
        order by platform, username, updated_at desc nulls last, id desc
        on conflict (platform, username) do update
        set username_picture_url = coalesce(excluded.username_picture_url, social_user.username_picture_url),
            updated_at = greatest(coalesce(social_user.updated_at, excluded.updated_at), excluded.updated_at)
        """
    )
    op.execute(
        """
        update social_comments sc
        set social_user_id = su.id
        from social_user su
        where sc.platform = su.platform
          and sc.username = su.username
          and sc.social_user_id is null
        """
    )
    op.execute(
        """
        create index if not exists idx_social_comments_social_user_id
        on social_comments (social_user_id)
        """
    )
    op.execute(
        """
        do $$
        begin
            if not exists (
                select 1
                from pg_constraint
                where conname = 'social_comments_social_user_id_fkey'
            ) then
                alter table social_comments
                    add constraint social_comments_social_user_id_fkey
                    foreign key (social_user_id) references social_user(id) on delete set null;
            end if;
        end
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table social_comments
            drop constraint if exists social_comments_social_user_id_fkey
        """
    )
    op.execute("drop index if exists idx_social_comments_social_user_id")
    op.execute(
        """
        alter table if exists social_comments
            drop column if exists social_user_id
        """
    )
    op.execute("drop table if exists social_user")
