from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260905_0084"
down_revision = "20260903_0083"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table social_comment_enrichments
        drop constraint if exists social_comment_enrichments_step_status_check
        """
    )
    op.execute(
        """
        alter table social_comment_enrichments
        add constraint social_comment_enrichments_step_status_check
        check (
            sentiment_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED', 'SKIPPED')
            and emotion_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED', 'SKIPPED')
            and embedding_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED', 'SKIPPED')
        )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        update social_comment_enrichments
        set sentiment_status = case when sentiment_status = 'SKIPPED' then 'PENDING' else sentiment_status end,
            sentiment_error_message = case when sentiment_status = 'SKIPPED' then null else sentiment_error_message end,
            emotion_status = case when emotion_status = 'SKIPPED' then 'PENDING' else emotion_status end,
            emotion_error_message = case when emotion_status = 'SKIPPED' then null else emotion_error_message end,
            embedding_status = case when embedding_status = 'SKIPPED' then 'PENDING' else embedding_status end,
            embedding_error_message = case when embedding_status = 'SKIPPED' then null else embedding_error_message end,
            processed_at = null,
            updated_at = now()
        where sentiment_status = 'SKIPPED'
           or emotion_status = 'SKIPPED'
           or embedding_status = 'SKIPPED'
        """
    )
    op.execute(
        """
        alter table social_comment_enrichments
        drop constraint if exists social_comment_enrichments_step_status_check
        """
    )
    op.execute(
        """
        alter table social_comment_enrichments
        add constraint social_comment_enrichments_step_status_check
        check (
            sentiment_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED')
            and emotion_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED')
            and embedding_status in ('PENDING', 'PROCESSING', 'DONE', 'FAILED')
        )
        """
    )
