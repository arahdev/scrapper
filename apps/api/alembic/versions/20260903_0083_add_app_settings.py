from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260903_0083"
down_revision = "20260903_0082"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists app_settings (
            key text primary key,
            value text not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        """
        insert into app_settings (key, value)
        values ('content_mature_hours', '2')
        on conflict (key) do nothing
        """
    )
    op.execute(
        """
        do $$
        begin
            if not exists (
                select 1
                from pg_constraint
                where conname = 'app_settings_content_mature_hours_check'
            ) then
                alter table app_settings
                    add constraint app_settings_content_mature_hours_check
                    check (
                        key <> 'content_mature_hours'
                        or value in (
                            '1', '2', '3', '4', '5', '6', '7', '8',
                            '9', '10', '11', '12', '13', '14', '15', '16',
                            '17', '18', '19', '20', '21', '22', '23', '24'
                        )
                    );
            end if;
        end $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "alter table if exists app_settings drop constraint if exists app_settings_content_mature_hours_check"
    )
    op.execute("delete from app_settings where key = 'content_mature_hours'")
