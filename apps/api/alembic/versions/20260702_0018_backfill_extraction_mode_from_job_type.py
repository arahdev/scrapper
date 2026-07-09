from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0018"
down_revision = "20260702_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        update social_extraction_jobs
        set extraction_mode = job_type
        where coalesce(extraction_mode, '') = ''
          and job_type in ('post', 'caption', 'comment')
        """
    )


def downgrade() -> None:
    pass
