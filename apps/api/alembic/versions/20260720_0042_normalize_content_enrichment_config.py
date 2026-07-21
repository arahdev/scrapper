from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260720_0042"
down_revision = "20260720_0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_content_enrichment_configs (
            id bigserial primary key,
            model_provider varchar(50) not null,
            model_name varchar(100) not null,
            prompt_version varchar(30) not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_content_enrichment_configs_provider_model_prompt_key
                unique (model_provider, model_name, prompt_version)
        )
        """
    )
    op.execute(
        """
        insert into social_content_enrichment_configs (
            model_provider, model_name, prompt_version, created_at, updated_at
        )
        select distinct
            coalesce(model_provider, ''),
            coalesce(model_name, ''),
            coalesce(prompt_version, ''),
            now(),
            now()
        from social_content_enrichments
        on conflict (model_provider, model_name, prompt_version) do nothing
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add column if not exists config_id bigint
        """
    )
    op.execute(
        """
        update social_content_enrichments e
        set config_id = c.id
        from social_content_enrichment_configs c
        where c.model_provider = coalesce(e.model_provider, '')
          and c.model_name = coalesce(e.model_name, '')
          and c.prompt_version = coalesce(e.prompt_version, '')
          and e.config_id is null
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            alter column config_id set not null
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add constraint social_content_enrichments_config_id_fkey
            foreign key (config_id)
            references social_content_enrichment_configs(id)
            on delete restrict
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_social_content_prompt_model_key
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add constraint social_content_enrichments_social_content_config_key
            unique (social_content_id, config_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_enrichments_config_id
        on social_content_enrichments (config_id)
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
            drop column if exists confidence
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop column if exists model_provider,
            drop column if exists model_name,
            drop column if exists prompt_version
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_enrichments
            add column if not exists confidence numeric(5, 4) null,
            add column if not exists model_provider varchar(50) null,
            add column if not exists model_name varchar(100) null,
            add column if not exists prompt_version varchar(30) null
        """
    )
    op.execute(
        """
        update social_content_enrichments e
        set model_provider = c.model_provider,
            model_name = c.model_name,
            prompt_version = c.prompt_version
        from social_content_enrichment_configs c
        where c.id = e.config_id
        """
    )
    op.execute("drop index if exists idx_social_content_enrichments_config_id")
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_social_content_config_key
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop constraint if exists social_content_enrichments_config_id_fkey
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            drop column if exists config_id
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add constraint social_content_enrichments_confidence_check
            check (confidence is null or confidence between 0 and 1)
        """
    )
    op.execute(
        """
        alter table if exists social_content_enrichments
            add constraint social_content_enrichments_social_content_prompt_model_key
            unique (social_content_id, prompt_version, model_name)
        """
    )
    op.execute("drop table if exists social_content_enrichment_configs")
