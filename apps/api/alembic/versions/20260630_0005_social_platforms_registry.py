from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260630_0005"
down_revision = "20260630_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_platforms (
            name varchar(100) primary key,
            display_name varchar(255) not null,
            base_url text not null,
            worker_url text not null,
            is_active boolean not null default true,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        """
        insert into social_platforms (name, display_name, base_url, worker_url, is_active)
        values
            ('instagram', 'Instagram', 'https://www.instagram.com', 'http://localhost:8010', true),
            ('twitter', 'Twitter / X', 'https://x.com', 'http://localhost:8020', true),
            ('threads', 'Threads', 'https://www.threads.net', 'http://localhost:8030', true)
        on conflict (name) do update
        set display_name = excluded.display_name,
            base_url = excluded.base_url,
            worker_url = excluded.worker_url,
            is_active = excluded.is_active,
            updated_at = now()
        """
    )


def downgrade() -> None:
    op.execute("drop table if exists social_platforms")
