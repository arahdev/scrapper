from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260630_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists instagram_accounts (
            id uuid primary key,
            platform text not null default 'instagram',
            account_key text not null unique,
            label text not null,
            username text,
            storage_state_path text not null unique,
            session_status text not null default 'SESSION_NOT_FOUND',
            last_checked_at timestamptz,
            created_at timestamptz not null,
            updated_at timestamptz not null
        )
        """
    )
    op.execute(
        "alter table instagram_accounts add column if not exists platform text not null default 'instagram'"
    )
    op.execute(
        "update instagram_accounts set platform = 'instagram' where coalesce(platform, '') = ''"
    )
    op.execute(
        """
        create table if not exists instagram_target_accounts (
            id uuid primary key,
            platform text not null default 'instagram',
            label text not null,
            username text not null unique,
            target_url text not null unique,
            created_at timestamptz not null,
            updated_at timestamptz not null
        )
        """
    )
    op.execute(
        "alter table instagram_target_accounts add column if not exists platform text not null default 'instagram'"
    )
    op.execute(
        "update instagram_target_accounts set platform = 'instagram' where coalesce(platform, '') = ''"
    )
    op.execute(
        """
        create table if not exists instagram_extraction_configs (
            id uuid primary key,
            platform text not null default 'instagram',
            name text not null,
            extraction_mode text not null,
            candidate_selector text not null,
            columns_json text not null,
            next_button_selector text,
            created_at timestamptz not null,
            updated_at timestamptz not null
        )
        """
    )
    op.execute(
        "alter table instagram_extraction_configs add column if not exists platform text not null default 'instagram'"
    )
    op.execute(
        "update instagram_extraction_configs set platform = 'instagram' where coalesce(platform, '') = ''"
    )


def downgrade() -> None:
    op.execute("drop table if exists instagram_extraction_configs")
    op.execute("drop table if exists instagram_target_accounts")
    op.execute("drop table if exists instagram_accounts")
