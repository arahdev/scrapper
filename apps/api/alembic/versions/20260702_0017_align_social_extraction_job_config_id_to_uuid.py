from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0017"
down_revision = "20260702_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1
                from information_schema.columns
                where table_name = 'social_extraction_jobs'
                  and column_name = 'config_id'
                  and data_type <> 'uuid'
            ) then
                alter table social_extraction_jobs rename column config_id to legacy_config_id;
                alter table social_extraction_jobs add column config_id uuid null;
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        do $$
        begin
            if not exists (
                select 1
                from information_schema.table_constraints
                where table_name = 'social_extraction_jobs'
                  and constraint_name = 'social_extraction_jobs_config_id_fkey'
            ) then
                alter table social_extraction_jobs
                    add constraint social_extraction_jobs_config_id_fkey
                    foreign key (config_id) references social_extraction_configs(id)
                    on delete set null;
            end if;
        end
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_extraction_jobs
            drop constraint if exists social_extraction_jobs_config_id_fkey
        """
    )
