from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260709_0031"
down_revision = "20260709_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists app_auth_login_throttles (
            scope text not null,
            identifier text not null,
            failure_count integer not null default 0,
            last_failed_at timestamptz,
            locked_until timestamptz,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            primary key (scope, identifier)
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_app_auth_login_throttles_locked_until
            on app_auth_login_throttles (locked_until)
            where locked_until is not null
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_app_auth_login_throttles_locked_until")
    op.execute("drop table if exists app_auth_login_throttles")
