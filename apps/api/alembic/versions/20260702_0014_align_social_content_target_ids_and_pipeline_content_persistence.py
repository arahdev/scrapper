from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0014"
down_revision = "20260702_0013"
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
                where table_name = 'social_contents'
                  and column_name = 'target_account_id'
                  and data_type <> 'uuid'
            ) then
                alter table social_contents rename column target_account_id to legacy_target_account_id;
                alter table social_contents alter column legacy_target_account_id drop not null;
                alter table social_contents add column target_account_id uuid null;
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
                select 1
                from information_schema.columns
                where table_name = 'social_extraction_jobs'
                  and column_name = 'target_account_id'
                  and data_type <> 'uuid'
            ) then
                alter table social_extraction_jobs rename column target_account_id to legacy_target_account_id;
                alter table social_extraction_jobs add column target_account_id uuid null;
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
                where table_name = 'social_contents'
                  and constraint_name = 'social_contents_target_account_id_fkey'
            ) then
                alter table social_contents
                    add constraint social_contents_target_account_id_fkey
                    foreign key (target_account_id) references social_target_accounts(id)
                    on delete set null;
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
                  and constraint_name = 'social_extraction_jobs_target_account_id_fkey'
            ) then
                alter table social_extraction_jobs
                    add constraint social_extraction_jobs_target_account_id_fkey
                    foreign key (target_account_id) references social_target_accounts(id)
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
            drop constraint if exists social_extraction_jobs_target_account_id_fkey
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop constraint if exists social_contents_target_account_id_fkey
        """
    )
