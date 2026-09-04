from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260903_0082"
down_revision = "20260902_0081"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists pipeline_statuses
            add column if not exists schedule_mode text not null default 'interval'
        """
    )
    op.execute(
        """
        alter table if exists pipeline_statuses
            add column if not exists schedule_interval_hours integer not null default 6
        """
    )
    op.execute(
        """
        alter table if exists pipeline_statuses
            add column if not exists schedule_fixed_times text[] not null default '{}'::text[]
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1
                from information_schema.tables
                where table_name = 'pipeline_statuses'
            ) and not exists (
                select 1
                from pg_constraint
                where conname = 'pipeline_statuses_schedule_mode_check'
            ) then
                alter table pipeline_statuses
                    add constraint pipeline_statuses_schedule_mode_check
                    check (schedule_mode in ('interval', 'fixed_time'));
            end if;
        end $$;
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1
                from information_schema.tables
                where table_name = 'pipeline_statuses'
            ) and not exists (
                select 1
                from pg_constraint
                where conname = 'pipeline_statuses_schedule_interval_hours_check'
            ) then
                alter table pipeline_statuses
                    add constraint pipeline_statuses_schedule_interval_hours_check
                    check (schedule_interval_hours >= 1);
            end if;
        end $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "alter table if exists pipeline_statuses drop constraint if exists pipeline_statuses_schedule_interval_hours_check"
    )
    op.execute(
        "alter table if exists pipeline_statuses drop constraint if exists pipeline_statuses_schedule_mode_check"
    )
    op.execute("alter table if exists pipeline_statuses drop column if exists schedule_fixed_times")
    op.execute("alter table if exists pipeline_statuses drop column if exists schedule_interval_hours")
    op.execute("alter table if exists pipeline_statuses drop column if exists schedule_mode")
