from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260720_0040"
down_revision = "20260715_0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_content_enrichments (
            id bigserial primary key,
            social_content_id bigint not null,
            should_enrich boolean null,
            skip_reason varchar(40) null,
            primary_topic varchar(60) null,
            subtopic varchar(60) null,
            confidence numeric(5, 4) null,
            enrichment_status varchar(20) not null default 'PENDING',
            model_provider varchar(50) null,
            model_name varchar(100) null,
            prompt_version varchar(30) null,
            input_text_hash varchar(64) null,
            input_token_count integer null,
            output_token_count integer null,
            error_message text null,
            processed_at timestamptz null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_content_enrichments_social_content_id_fkey
                foreign key (social_content_id) references social_contents(id) on delete cascade,
            constraint social_content_enrichments_status_check
                check (
                    enrichment_status in (
                        'PENDING',
                        'PROCESSING',
                        'DONE',
                        'FAILED',
                        'SKIPPED'
                    )
                ),
            constraint social_content_enrichments_skip_reason_check
                check (
                    skip_reason is null
                    or skip_reason in (
                        'COMMERCIAL',
                        'LOW_INFORMATION',
                        'SPAM_ENGAGEMENT',
                        'PERSONAL_NON_PUBLIC',
                        'OTHER'
                    )
                ),
            constraint social_content_enrichments_confidence_check
                check (confidence is null or confidence between 0 and 1),
            constraint social_content_enrichments_input_token_count_check
                check (input_token_count is null or input_token_count >= 0),
            constraint social_content_enrichments_output_token_count_check
                check (output_token_count is null or output_token_count >= 0),
            constraint social_content_enrichments_result_check
                check (
                    enrichment_status in ('PENDING', 'PROCESSING', 'FAILED')
                    or (
                        enrichment_status = 'SKIPPED'
                        and should_enrich = false
                        and skip_reason is not null
                        and primary_topic is null
                        and subtopic is null
                    )
                    or (
                        enrichment_status = 'DONE'
                        and should_enrich = true
                        and skip_reason is null
                        and primary_topic is not null
                        and subtopic is not null
                    )
                ),
            constraint social_content_enrichments_social_content_prompt_model_key
                unique (social_content_id, prompt_version, model_name)
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_enrichments_social_content_id
        on social_content_enrichments (social_content_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_enrichments_enrichment_status
        on social_content_enrichments (enrichment_status)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_enrichments_primary_subtopic
        on social_content_enrichments (primary_topic, subtopic)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_enrichments_should_enrich
        on social_content_enrichments (should_enrich)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_enrichments_processed_at
        on social_content_enrichments (processed_at)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_content_enrichments_processed_at")
    op.execute("drop index if exists idx_social_content_enrichments_should_enrich")
    op.execute("drop index if exists idx_social_content_enrichments_primary_subtopic")
    op.execute("drop index if exists idx_social_content_enrichments_enrichment_status")
    op.execute("drop index if exists idx_social_content_enrichments_social_content_id")
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_social_content_prompt_model_key
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_result_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_output_token_count_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_input_token_count_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_confidence_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_skip_reason_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_status_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_social_content_id_fkey
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_pkey
        """
    )
    op.execute("drop table if exists social_content_enrichments")
