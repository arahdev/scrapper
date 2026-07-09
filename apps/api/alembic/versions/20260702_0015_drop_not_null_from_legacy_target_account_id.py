from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0015"
down_revision = "20260702_0014"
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
                  and column_name = 'legacy_target_account_id'
                  and is_nullable = 'NO'
            ) then
                alter table social_contents
                    alter column legacy_target_account_id drop not null;
            end if;
        end
        $$;
        """
    )


def downgrade() -> None:
    pass
