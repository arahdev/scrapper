from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260630_0004"
down_revision = "20260630_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1 from information_schema.tables
                where table_schema = 'public' and table_name = 'instagram_accounts'
            ) then
                alter table instagram_accounts rename to social_source_accounts;
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1 from information_schema.tables
                where table_schema = 'public' and table_name = 'instagram_target_accounts'
            ) then
                alter table instagram_target_accounts rename to social_target_accounts;
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1 from information_schema.tables
                where table_schema = 'public' and table_name = 'instagram_extraction_configs'
            ) then
                alter table instagram_extraction_configs rename to social_extraction_configs;
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists instagram_target_accounts_username_key
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists instagram_target_accounts_target_url_key
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists social_target_accounts_username_key
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists social_target_accounts_target_url_key
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            add constraint social_target_accounts_platform_username_key unique (platform, username)
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            add constraint social_target_accounts_platform_target_url_key unique (platform, target_url)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists social_target_accounts_platform_username_key
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            drop constraint if exists social_target_accounts_platform_target_url_key
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            add constraint instagram_target_accounts_username_key unique (username)
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            add constraint instagram_target_accounts_target_url_key unique (target_url)
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1 from information_schema.tables
                where table_schema = 'public' and table_name = 'social_extraction_configs'
            ) then
                alter table social_extraction_configs rename to instagram_extraction_configs;
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1 from information_schema.tables
                where table_schema = 'public' and table_name = 'social_target_accounts'
            ) then
                alter table social_target_accounts rename to instagram_target_accounts;
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1 from information_schema.tables
                where table_schema = 'public' and table_name = 'social_source_accounts'
            ) then
                alter table social_source_accounts rename to instagram_accounts;
            end if;
        end
        $$;
        """
    )
